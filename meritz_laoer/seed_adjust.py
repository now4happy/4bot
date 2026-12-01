# v2.28.0 (2026-12-01): 판 73 — 재편으로 나뉜 F 에 reorg_split(재편분리) 표시 — F 가 없어질 때까지 유지, 미리보기·재편 보고에 표시
# seed_adjust.py — v2.28.0 (2026-12-01): ① 설정이 바뀌어도 F 를 자동으로 다시 나누지 않음. 버킷 시드만 바뀌면 기록(seed_sig)만 갱신. F 완성 기준 금액이 바뀌면 sync_seed 가 미리보기를 만들고 승인(apply_approved)일 때만 adjust 실행, keep 은 기록만 갱신.
#   대기 상태는 F 상태 파일(st['seed_pending'])에 저장 → 재시작해도 남음. ② adjust: locked·rebuy_pending·indep·kind 보존, absorbed 와 미체결 주문의 floor_id·box_id 재매핑 표, 원가 0 덩어리가 있으면 아무것도 안 바꾸고 알림.
# 예전 머리말 — v2.9.0 6차 (2026-11-22, 판 33): 잔고 동기화의 둘째 일 = F 완성 기준 금액 조정
# 잔고 동기화 = (1) 잔고 대조(TW.reconcile) + (2) F 완성 기준 금액 조정(이 파일). 순수 계산 — 주문·API·파일을 안 만지고, F 상태(st)만 바꿈.
# 규칙 (판 33 지시, 실행 시점은 v2.28.0 부터 승인 때만):
#   · 시드가 커지면 다 채워졌던 F 도 새 시드까지 다시 채움 — 높은 F(평단 높은 F)부터 먼저. 모자란 만큼은 아래 F·미완성 F가 들고 있던 주식을 가져와 합침.
#   · 아래 F 가 합쳐도 안 차면 미완성 F 로 남음 (그때 매매 모드가 스나이퍼면 버킷으로, 탑쌓기면 탑쌓기 칸으로 이어감). 합쳐서 차면 완성으로 인식.
#   · 시드가 줄면 같은 보유 주식을 더 작은 F·더 작은 버킷(버킷 = 시드 8%)으로 다시 나눔 → F·버킷이 늘어남. 평단은 다시 계산.
# 주식 수·원금 합계는 절대 안 바뀜 (다시 나누기만 함). 합계가 어긋나면 아무것도 안 바꾸고 알림만.
# 기준 시드 기록: 상태(st)의 seed_sig = [F 완성 기준 금액, 버킷 시드]. 기록이 없으면(처음) 지금 값을 기록만 하고 안 바꿈 — 배포 순간 옛 F가 멋대로 다시 나뉘지 않게.
import copy
import hashlib
import json

import tower_strategy as TW

TOL = TW.TOL_USD


def _f(v):
    return TW._f(v)


def sig_of(s):
    """(F 완성 기준 금액, 버킷 시드) — F 완성 기준 금액은 F 완성 기준(tower_floor_usd), 버킷 시드는 버킷 크기의 바탕(tower_box_seed_usd)"""
    return [float(TW.params(s)[0]), float(TW.box_seed(s))]


def _lots(st):
    """높은 F 부터 주식 덩어리 [(주, 원가, 출처(옛 F id, 옛 버킷 id 또는 None))]. 미완성 F(버킷 있음)은 버킷 평단 높은 순, 완성 F는 F 전체 1덩어리"""
    out = []
    for f in TW.top_down(st):
        if int(_f(f.get("qty"))) <= 0:
            continue
        if TW.is_tower(f):
            out.append((int(f["qty"]), _f(f["cost"]), (int(f["id"]), None)))
        else:
            bs = sorted(TW.boxes_view(f), key=lambda b: -TW.box_avg(b))
            out += [(int(b["qty"]), _f(b["cost"]), (int(f["id"]), int(b["id"]))) for b in bs]
    return out


def _take(lots, need):
    """lots 맨 앞에서 원가 need 달러어치 주식을 가져옴 (정수 주). → (가져온 덩어리, 남은 lots). 덩어리의 셋째 칸(출처)은 그대로 따라감"""
    got, lots = [], list(lots)
    left = need
    while lots and left > TOL:
        q, c, *src = lots[0]
        p = c / q
        n = min(q, max(1, int(round(left / p))))
        cost = c if n == q else round(c * n / q, 4)
        got.append((n, cost, *src))
        left -= cost
        lots[0] = (q - n, round(c - cost, 4), *src)
        if lots[0][0] <= 0:
            lots.pop(0)
    return got, lots


def _split_boxes(st, lots, portion):
    """미완성 F의 주식 덩어리들을 버킷으로 나눔: 버킷 하나 ≈ portion 달러 (마지막은 남은 몫)"""
    boxes, cur_q, cur_c, parts = [], 0, 0.0, {}
    for q, c, *src in lots:
        p = c / q
        while q > 0:
            room = portion - cur_c
            n = q if room <= 0 else min(q, max(1, int(round(room / p))))
            cost = c if n == q else round(c * n / q, 4)
            cur_q, cur_c, q, c = cur_q + n, cur_c + cost, q - n, round(c - cost, 4)
            if src:
                parts[src[0]] = parts.get(src[0], 0) + n
            if cur_c >= portion - p / 2:
                boxes.append({"id": TW.next_box_id(st), "qty": cur_q, "cost": round(cur_c, 4), "ono": "", "_src": parts})
                cur_q, cur_c, parts = 0, 0.0, {}
    if cur_q > 0:
        boxes.append({"id": TW.next_box_id(st), "qty": cur_q, "cost": round(cur_c, 4), "ono": "", "_src": parts})
    return boxes


def _snapshot(st):
    return [(int(f["id"]), int(_f(f["qty"])), _f(f["cost"]), TW.floor_avg(f), TW.is_complete(f), len(TW.boxes_view(f)) if not TW.is_tower(f) else 0) for f in TW.top_down(st) if int(_f(f.get("qty"))) > 0]


def _bad_lots(lots):
    """수량이 있는데 원가가 0 이하인 덩어리"""
    return [x for x in lots if x[0] > 0 and x[1] <= 0]


def _share(parts_by_new):
    """{새 위치: 주식수} → 많이 받은 순서의 위치 목록 (같으면 먼저 만든 것)"""
    return [k for k, _n in sorted(parts_by_new.items(), key=lambda kv: -kv[1])]


def _restore_boxes(st, old_floors, floors, refs):
    """새 버킷에 옛 버킷의 번호·주문번호(ono)·층 태그를 되살리고 {(옛 F, 옛 버킷): [(새 F 객체, 새 버킷 id), ...많이 받은 순]} 를 돌려줌"""
    old_box = {(int(f["id"]), int(b["id"])): b for f in old_floors for b in TW.boxes_view(f)}
    dest = {}
    for f in floors:
        for b in f.get("boxes") or []:
            parts = b.pop("_src", {})
            if len(parts) == 1:
                key, n = next(iter(parts.items()))
                ob = old_box.get(key)
                if ob is not None:
                    if n == int(ob["qty"]) == int(b["qty"]) and ob["id"] > 0:
                        b["id"] = int(ob["id"])                        # 옛 버킷 그대로면 번호 유지
                    if ob.get("lot_type"):
                        b["lot_type"] = ob["lot_type"]
            for key, n in parts.items():
                if key[1] is not None:
                    dest.setdefault(key, []).append((n, f, int(b["id"])))
    out = {k: [(f, bid) for _n, f, bid in sorted(v, key=lambda x: -x[0])] for k, v in dest.items()}
    wanted = {(int(_f(o.get("floor_id"))), int(_f(o.get("box_id")))) for o in refs if o.get("box_id") is not None and o.get("floor_id") is not None}
    for key in sorted(old_box, key=lambda k: (k not in wanted, k)):
        ono = old_box[key].get("ono")
        if not ono:
            continue
        for f, bid in out.get(key, []):                                # 가장 많이 받은 버킷부터, 주문번호가 비어 있는 곳
            b = next(x for x in f["boxes"] if int(x["id"]) == bid)
            if not b.get("ono"):
                b["ono"] = ono
                break
    return out


def _carry_flags(old_by_id, floors, flows):
    """flows = {옛 F id: {새 F 번호(index): 주}}. 잠금·합병 제외·오늘 매도 금지 기록은 주식이 옮겨간 모든 F 로, 재매수 대기는 옮겨간 미완성 F 로(전부 완성이면 가장 많이 받은 F 에) → 알림"""
    notes = []
    for f in floors:
        srcs = [(n[f["_k"]], fid) for fid, n in flows.items() if f["_k"] in n]
        if srcs:
            main_old = old_by_id[max(srcs, key=lambda x: x[0])[1]]
            f["kind"] = main_old.get("kind") or f["kind"]
    for fid, dest in flows.items():
        old = old_by_id[fid]
        targets = [next(f for f in floors if f["_k"] == k) for k in _share(dest)]
        for f in targets:
            for key in ("locked", "indep", "reorg_split"):
                if old.get(key):
                    f[key] = True
            if old.get("merged_sell_nos"):
                f["merged_sell_nos"] = sorted(set(f.get("merged_sell_nos") or []) | set(old["merged_sell_nos"]))
        if len(targets) > 1:
            for f in targets:
                f["reorg_split"] = True                                # v2.28.0: 옛 F 하나가 나뉜 F 들 — 다음 동기화가 다시 합치지 않게
        if old.get("rebuy_pending"):
            open_t = [f for f in targets if not f["done"]]
            for f in open_t or targets[:1]:
                f["rebuy_pending"] = True
            if not open_t:
                notes.append(f"확인 필요: 재매수 대기였던 F 의 주식이 모두 완성 F 로 옮겨졌어요. 재매수 대기 표시는 남겨 뒀고, 그 F 매수가 없으면 저절로 풀리지 않아요 (원가 ${_f(targets[0]['cost']):,.0f} F)")
        if old.get("merge_due") is not None and not targets[0]["done"]:
            targets[0]["merge_due"] = old["merge_due"]
    for f in floors:
        if f.get("locked"):
            f["boxes"] = []                                            # 잠긴 F 는 탑 매도 대상이라 버킷을 안 씀 (_merge 와 같음)
    return notes


def _remap_orders(st_old, floors, flows, boxmap, refs):
    """미체결·당일 주문 참조 표. → ({주문번호: {floor_id, box_id, new_floor, closes, spill} 또는 {"hold": True}}, {예약한 새 F 옛 번호: 새 번호}, {옛 F id: [새 F id 많이 받은 순]})"""
    kmap = {f["_k"]: int(f["id"]) for f in floors}
    fmap = {fid: [kmap[k] for k in _share(dest)] for fid, dest in flows.items()}
    done_floor = {int(f["id"]): TW.is_tower(f) for f in floors}
    complete = {int(f["id"]): TW.is_complete(f) for f in floors}
    nxt = len(floors) + 1
    reserved, remap = {}, {}

    def is_pending_new(o):
        return str(o.get("kind") or "").startswith("buy") and isinstance(o.get("new_floor"), dict) and TW.applied_qty(st_old, o) == 0

    for o in refs:                                                     # 아직 없는 새 F 를 가리키는 주문: 새 번호 예약 (새 F 번호와 겹치지 않게)
        if is_pending_new(o):
            key = int(_f(o["new_floor"].get("id")))
            if key not in reserved:
                reserved[key], nxt = nxt, nxt + 1
    for o in refs:
        no = str(o.get("no") or "").strip()
        if not no:
            continue
        prev = (st_old.get("order_remap") or {}).get(no)
        if isinstance(prev, dict) and prev.get("hold"):
            remap[no] = prev
            continue
        eff = TW.remapped_order(o, prev) if isinstance(prev, dict) else o
        r = {}
        if eff.get("closes"):
            r["closes"] = sorted({fmap[int(_f(c))][0] for c in eff["closes"] if int(_f(c)) in fmap})
        if is_pending_new(eff):
            nid = reserved[int(_f(eff["new_floor"].get("id")))]
            r.update(floor_id=nid, box_id=None, new_floor=dict(eff["new_floor"], id=nid))
        elif eff.get("floor_id") is not None:
            old = TW._by_id(st_old, eff.get("floor_id")) or TW._by_moved_id(st_old, eff.get("floor_id"))
            fid = int(old["id"]) if old is not None else None
            if fid not in fmap:
                r = {"hold": True}
            else:
                dest = [(i, None) for i in fmap[fid]]
                bid = eff.get("box_id")
                if bid is not None:
                    hits = [(int(f["id"]), b) for f, b in boxmap.get((fid, int(_f(bid))), [])]
                    if hits:                                           # 그 버킷의 주식이 간 곳 먼저, 그 다음 같은 옛 F 를 받은 다른 곳
                        dest = hits + [d for d in dest if d[0] not in {h[0] for h in hits}]
                dest = [(i, None if done_floor[i] else b) for i, b in dest]
                if str(eff.get("kind") or "").startswith("buy"):   # 매수는 옮겨간 곳 중 미완성 F 먼저
                    dest.sort(key=lambda d: complete[d[0]])
                r.update(floor_id=dest[0][0], box_id=dest[0][1])
                if str(eff.get("kind")) == "sell" and len(dest) > 1:
                    r["spill"] = [list(d) for d in dest[1:]]
                if isinstance(eff.get("new_floor"), dict):
                    r["new_floor"] = dict(eff["new_floor"], id=dest[0][0])
        if r:
            remap[no] = r
    return remap, reserved, fmap


def adjust(st, s, refs=()):
    """F 완성 기준 금액 재편 실행 (v2.28.0: 승인 때만 부름 — apply_approved). 시드(sig)가 안 바뀌었으면 아무것도 안 함. refs = 주문 기록의 주문 dict 들(미체결 참조 옮기기).
    → (st, 알림 글자 목록). 못 바꾸면 st 는 그대로이고 알림 첫 줄이 'F 완성 기준 금액 조정 중단'"""
    TW.ensure_state(st)
    cur = sig_of(s)
    old = st.get("seed_sig")
    if not (isinstance(old, list) and len(old) == 2):
        st["seed_sig"] = cur                                  # 처음: 기록만
        return st, []
    if [float(old[0]), float(old[1])] == cur:
        return st, []
    tq, tc = TW.totals(st)
    if tq <= 0:
        st["seed_sig"] = cur
        return st, []
    fu, _nfl, gap = TW.params(s)
    portion = TW.portion_usd(s)
    tower_mode = TW.trade_mode(s) == "tower"
    start_usd = _f((s or {}).get("tower_floor1_start_usd"))
    before = _snapshot(st)
    work = copy.deepcopy(st)                                           # 중간에 멈춰도 st 는 안 바뀌게 사본에서 만듦
    old_floors = copy.deepcopy(work["floors"])
    old_by_id = {int(f["id"]): f for f in old_floors}
    lots = _lots(work)
    bad = _bad_lots(lots)
    if bad:
        where = ", ".join(f"{x[2][0]}번 F {x[0]}주" for x in bad)
        return st, [f"F 완성 기준 금액 조정 중단: 원가가 0 이하인 보유분이 있어요 ({where}). 아무것도 안 바꿨어요. 장부 원가를 확인해 주세요"]
    new = []
    while lots:
        got, lots = _take(lots, fu)
        if not got:
            break
        new.append(got)
    # 새 F 만들기 (높은 F 부터 번호). 마지막 F 가 시드에 못 미치면 미완성
    floors, flows = [], {}
    for i, got in enumerate(new, 1):
        q, c = sum(g[0] for g in got), sum(g[1] for g in got)
        f = TW._floor(i, q, c, fu, "seed_adjust")
        f["_k"] = i
        for g in got:
            d = flows.setdefault(g[2][0], {})
            d[i] = d.get(i, 0) + g[0]
        if c >= fu - TOL:
            f["done"] = True
        else:
            TW._topup_setup(f, gap, start_usd)                # 탑쌓기 칸(levels·base_usd) — 탑쌓기 매매면 이 칸으로 이어서 채움
            if not tower_mode:
                f["boxes"] = _split_boxes(work, got, portion)    # 스나이퍼 매매면 버킷으로 이어감
        floors.append(f)
    nq, nc = sum(f["qty"] for f in floors), round(sum(f["cost"] for f in floors), 4)
    if nq != tq or abs(nc - tc) > 0.05:
        return st, [f"F 완성 기준 금액 조정 중단: 다시 나눈 합계({nq}주·${nc:,.2f})가 장부 합계({tq}주·${tc:,.2f})와 달라 아무것도 안 바꿨어요 (확인 필요)"]
    boxmap = _restore_boxes(work, old_floors, floors, refs)
    flag_notes = _carry_flags(old_by_id, floors, flows)
    floors.sort(key=TW.floor_avg)
    for i, f in enumerate(sorted(floors, key=lambda x: -TW.floor_avg(x)), 1):
        f["id"] = i
    remap, reserved, fmap = _remap_orders(st, floors, flows, boxmap, list(refs))
    sell_nos = {str(o.get("no")) for o in refs if str(o.get("kind")) == "sell" and o.get("no")}
    for o in refs:                                                     # 매도 주문이 나간 옛 F 의 주식을 받은 F 는 모두 같은 날 다시 안 팖
        no = str(o.get("no") or "")
        if no in sell_nos and no in remap and not remap[no].get("hold"):
            for fid in [remap[no]["floor_id"]] + [x[0] for x in remap[no].get("spill") or []]:
                f = next((x for x in floors if x["id"] == fid), None)
                if f is not None:
                    f["merged_sell_nos"] = sorted(set(f.get("merged_sell_nos") or []) | {no})
    absorbed, dropped = {}, []
    for key, prices in (work.get("absorbed") or {}).items():
        k = int(_f(key))
        nk = fmap[k][0] if k in fmap else reserved.get(k)
        if nk is None:
            dropped.append(k)
            continue
        merged = absorbed.setdefault(str(nk), [])
        merged += [p for p in prices if p not in merged]
    if dropped:
        flag_notes.append(f"확인 필요: 대상 F 를 알 수 없는 1층 흡수 가격 기록을 뺐어요 (옛 F 번호 {', '.join(map(str, sorted(dropped)))})")
    for f in floors:
        f.pop("_k", None)
    work["floors"] = floors
    work["next_id"] = max([len(floors)] + list(reserved.values())) + 1
    work["absorbed"] = absorbed
    if remap:
        work["order_remap"] = dict(work.get("order_remap") or {}, **remap)
    work["seed_sig"] = cur
    st.clear()
    st.update(work)
    lines = report(before, _snapshot(st), old, cur, portion, tower_mode, TW.portion_pct(s),
                   {int(f["id"]) for f in st["floors"] if f.get("reorg_split")})
    held = sorted(no for no, r in remap.items() if r.get("hold"))
    if held:
        lines.append(f"확인 필요: 가리키던 F 를 못 찾은 주문 {', '.join(held)} — 늦은 체결이 오면 F 에 넣지 않고 알려요")
    return st, lines + flag_notes


# ---------------------------------------------------------------- v2.28.0 미리보기·승인
def _fingerprint(st, s):
    """미리보기를 만든 때의 F·설정 모양. 승인할 때 달라졌으면 적용하지 않고 미리보기를 다시 보냄"""
    fl = [[int(f["id"]), int(_f(f.get("qty"))), round(_f(f.get("cost")), 2), _f(f.get("target")), bool(f.get("done")), bool(f.get("locked")),
           bool(f.get("rebuy_pending")), bool(f.get("indep")), bool(f.get("reorg_split")), [[b["id"], b["qty"], round(b["cost"], 2)] for b in TW.boxes_view(f)]] for f in TW.top_down(st)]
    raw = json.dumps([fl, sig_of(s), TW.portion_pct(s), TW.trade_mode(s)])
    return hashlib.sha1(raw.encode()).hexdigest()[:12]


def _floor_line(f):
    flags = [n for n, k in (("잠금", "locked"), ("재매수 대기", "rebuy_pending"), ("합병 제외", "indep")) if f.get(k)]
    bs = len(TW.boxes_view(f)) if not TW.is_tower(f) else 0
    return (f"· {int(f['id'])}번 F {int(_f(f.get('qty')))}주 · 원가 ${_f(f.get('cost')):,.0f} / 목표 ${_f(f.get('target')):,.0f} ({TW.source_ko(f)})" + (f" {TW.REORG_SPLIT_KO}" if f.get("reorg_split") else "") + f" · 평단 ${TW.floor_avg(f):,.2f} · "
            + ("완성" if TW.is_complete(f) else f"미완성 · 버킷 {bs}개") + (f" · {', '.join(flags)}" if flags else ""))


def preview_lines(st, s):
    """F 별 before / after (st 는 안 바꿈). → (줄 목록, 적용 가능 여부)"""
    old = st.get("seed_sig") or sig_of(s)
    lines = [f"F 완성 기준 금액이 ${float(old[0]):,.0f} → ${TW.params(s)[0]:,.0f} 로 바뀌었어요. 기존 F 는 아직 그대로예요.", "[지금 F]"]
    lines += [_floor_line(f) for f in TW.top_down(st) if int(_f(f.get("qty"))) > 0]
    sim, notes = adjust(copy.deepcopy(st), s)
    if notes and notes[0].startswith("F 완성 기준 금액 조정 중단"):
        return lines + [notes[0]], False
    lines.append("[재편하면]")
    lines += [_floor_line(f) for f in TW.top_down(sim)]
    lines += [x for x in notes if x.startswith("확인 필요")]
    if any(f.get("reorg_split") for f in TW.top_down(sim)):
        lines.append(f"'{TW.REORG_SPLIT_KO}' 표시는 나뉘는 F 에 붙어요. 그 F 는 없어질 때까지 자동 합병에서 빠져요 (완성·추가 매수 뒤에도 유지).")
    lines.append("[F 재편 적용] 을 눌러야만 바뀌어요. [기존 F 유지] 를 누르면 기존 F 는 두고 다시 묻지 않아요. 그동안 새로 만드는 F 는 새 금액이 목표예요.")
    return lines, True


def prompt_for(st, s):
    """대기 중인 미리보기를 지금 상태로 만들고 st['seed_pending'] 에 표시를 남김 → {"text", "buttons"}"""
    lines, can_apply = preview_lines(st, s)
    token = _fingerprint(st, s)
    st["seed_pending"] = {"fu": TW.params(s)[0], "token": token, "sent": False, "can_apply": can_apply}
    row = ([("F 재편 적용", f"sd:{token}:a")] if can_apply else []) + [("기존 F 유지", f"sd:{token}:k")]
    return {"text": "\n".join(lines), "buttons": [row]}


def sync_seed(st, s):
    """run_sync 가 부름 (F 는 절대 안 바꿈). → (st, 보낼 미리보기 또는 None). 버킷 시드만 바뀌면 기록만 갱신. F 완성 기준 금액이 바뀌었고 아직 못 보냈으면(또는 새 값이면) 미리보기"""
    TW.ensure_state(st)
    cur = sig_of(s)
    old = st.get("seed_sig")
    if not (isinstance(old, list) and len(old) == 2) or float(old[0]) == cur[0] or TW.totals(st)[0] <= 0:
        st["seed_sig"] = cur
        st.pop("seed_pending", None)
        return st, None
    pend = st.get("seed_pending")
    if (isinstance(pend, dict) and pend.get("sent") and _f(pend.get("fu")) == cur[0]
            and (pend.get("can_apply", True) or pend.get("token") == _fingerprint(st, s))):     # 적용 못 하는 상태였는데 F 가 바뀌었으면 다시 보냄
        return st, None
    return st, prompt_for(st, s)


def keep(st, s):
    """[기존 F 유지]: 기록만 새 값으로. F 는 안 바꿈"""
    st["seed_sig"] = sig_of(s)
    st.pop("seed_pending", None)
    return st


def check_token(st, s, token):
    """→ 'ok' | 'gone'(대기 없음·지난 버튼) | 'setting'(그 뒤 F 완성 기준 금액이 또 바뀜) | 'changed'(미리보기 뒤 F·버킷·설정이 바뀜)"""
    pend = st.get("seed_pending")
    if not isinstance(pend, dict) or pend.get("token") != token:
        return "gone"
    if _f(pend.get("fu")) != TW.params(s)[0]:
        return "setting"
    return "ok" if _fingerprint(st, s) == token else "changed"


def apply_approved(st, s, refs=()):
    """[F 재편 적용]: adjust 실행. → (성공 여부, 새 st(실패면 원본), 알림 목록)"""
    work = copy.deepcopy(st)
    work, notes = adjust(work, s, refs)
    if notes and notes[0].startswith("F 완성 기준 금액 조정 중단"):
        return False, st, notes
    work.pop("seed_pending", None)
    return True, work, notes


def report(before, after, old, cur, portion, tower_mode, pct, split_ids=()):
    """텔레그램 글자: 시드·F 크기 변화, F 별 평단 변화, 늘어난 버킷"""
    lines = [f"F 완성 기준 금액 조정: F 완성 기준 금액 ${old[0]:,.0f} → ${cur[0]:,.0f} · 버킷 시드 ${old[1]:,.0f} → ${cur[1]:,.0f} (버킷 시드의 {pct:g}% = ${portion:,.0f})"]
    lines.append(f"F 개수 {len(before)}개 → {len(after)}개 (주식 {sum(b[1] for b in before)}주 그대로)")
    rank = {b[0]: n + 1 for n, b in enumerate(sorted(after, key=lambda b: (b[3], -b[0])))}  # 스나이퍼 번호 (평단 오름차순)
    for fid, q, c, a, done, nb in after:
        was = next((b for b in before if b[0] == fid), None)
        tail = f"(전 {was[1]}주 · 평단 ${was[3]:,.2f})" if was else "(새 F)"
        state = "완성" if done else f"미완성 · 채움 ${c:,.0f} · " + (f"버킷 {nb}개" if not tower_mode else "탑쌓기 칸으로 이어감")
        lines.append(f"· {int(a)}F{rank[fid]} {q}주 · 평단 ${a:,.2f} {tail} · {state}" + (f" · {TW.REORG_SPLIT_KO}" if fid in split_ids else ""))
    added = [b for b in after if not any(b[0] == x[0] for x in before)]
    if len(after) > len(before):
        lines.append(f"늘어난 F: {', '.join(f'{int(b[3])}F{rank[b[0]]}' for b in added)}")
    bn_old = sum(b[5] for b in before)
    bn_new = sum(b[5] for b in after)
    if bn_new != bn_old:
        lines.append(f"미완성 F 의 버킷: {bn_old}개 → {bn_new}개 ({bn_new - bn_old:+d})")
    return lines
