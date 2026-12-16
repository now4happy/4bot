# briefing/state.py — 상태·sent 마커·latest.json 원자적 저장 (포트폴리오 스냅샷은 2026-11-26에 삭제됨)
# 브리핑 v1.0.9 (2026-12-14): need-watch 시간별 재체크와 함께 배포.
# 브리핑 v1.1.0 (2026-12-16): 실행마다 스냅샷(need_runs/) — history 날짜 파일은 하루 한 개를 덮어써서 시간별 값이 안 남았다.
#   정리는 need_runs/ 안의 이 형식 이름(스냅샷 파일)만 지운다. 보관: 기본 30일, 최대 500개 (먼저 오래된 것부터).
#   저장·정리는 O_NOFOLLOW 로 연 need_runs 디렉터리 FD 기준 · 이름은 fullmatch · 삭제 직전 재검증 (need_runs 링크면 아무것도 안 함).
#   권한: need_runs 0700 (이미 있어도 저장 때 fchmod) · 스냅샷 파일 0600 (fchmod) — 못 맞추면 내용을 쓰지 않는다.
import json
import os
import re
import stat
import tempfile

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
# 스냅샷 파일 이름: 2026-12-16T011001Z_ab12cd.json (UTC 실행 시각 + run_id). 정리는 이 형식만 지운다.
SNAP_DIR_NAME = "need_runs"
_SNAP_RE = re.compile(r"(\d{4}-\d{2}-\d{2})T\d{6}Z_[0-9A-Za-z-]{1,32}\.json")   # fullmatch 로만 쓴다 ($ 는 끝 개행도 허용함)
SNAP_RETENTION_DAYS = 30
SNAP_DIR_MODE = 0o700        # 비공개 (Muse 결정): 다른 로컬 사용자가 목록·파일을 못 보게
SNAP_FILE_MODE = 0o600
SNAP_MAX_FILES = 500


def expand(path):
    return os.path.expanduser(path)


def atomic_write_json(path, obj, mode=0o644):
    """임시 파일 → fsync → rename. 중간에 죽어도 옛 파일이 남는다."""
    path = expand(path)
    d = os.path.dirname(path) or "."
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmp_", suffix=".json", dir=d)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=2, sort_keys=False)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def read_json(path, default=None):
    try:
        with open(expand(path), "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


class State:
    def __init__(self, root):
        self.root = expand(root)
        self.hist_dir = os.path.join(self.root, "history")
        self.sent_dir = os.path.join(self.root, "sent")
        self.latest_path = os.path.join(self.root, "briefing_latest.json")
        self.state_path = os.path.join(self.root, "state.json")
        self.snap_dir = os.path.join(self.root, SNAP_DIR_NAME)

    def ensure(self):
        for d in (self.root, self.hist_dir, self.sent_dir):
            os.makedirs(d, exist_ok=True)

    # latest / history
    def read_latest(self):
        return read_json(self.latest_path, None)

    def save_latest(self, obj, date):
        self.ensure()
        atomic_write_json(self.hist_dir + "/%s.json" % date, obj)
        atomic_write_json(self.latest_path, obj)

    # 실행별 스냅샷 (need_runs/). 저장·정리 실패는 호출자가 잡는다 — 메시지 발송과 무관.
    # 저장·정리 모두 O_NOFOLLOW|O_DIRECTORY 로 연 need_runs 디렉터리 FD 기준으로만 한다 (dir_fd).
    # need_runs 가 심볼릭 링크·파일이면 열기가 실패해 아무것도 쓰거나 지우지 않는다 (밖의 파일을 지우지 않게).
    def snapshot_name(self, generated_at, run_id):
        """generated_at = 'YYYY-MM-DDTHH:MM:SSZ' → 'YYYY-MM-DDTHHMMSSZ_<run_id>.json'. 형식이 다르면 ValueError (fullmatch)."""
        name = "%s_%s.json" % (str(generated_at).replace(":", ""), run_id)
        if not _SNAP_RE.fullmatch(name):
            raise ValueError("스냅샷 이름 형식 아님")
        return name

    def snapshot_path(self, generated_at, run_id):
        return os.path.join(self.snap_dir, self.snapshot_name(generated_at, run_id))

    def _open_snap_dir(self, create):
        """need_runs 디렉터리 FD. 링크·디렉터리 아님이면 OSError. create=True 면 없을 때 만든다 (mkdir 는 링크를 따라가지 않음).
        create=True(저장)면 이미 있던 폴더도 FD 기준 fchmod 0700 으로 맞추고 확인한다 — 실패하면 OSError (저장 안 함)."""
        if create:
            os.makedirs(self.root, exist_ok=True)
            try:
                os.mkdir(self.snap_dir, SNAP_DIR_MODE)
            except FileExistsError:
                pass
        fd = os.open(self.snap_dir, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            if not stat.S_ISDIR(os.fstat(fd).st_mode):
                raise NotADirectoryError(self.snap_dir)
            if create:
                os.fchmod(fd, SNAP_DIR_MODE)
                if stat.S_IMODE(os.fstat(fd).st_mode) != SNAP_DIR_MODE:
                    raise PermissionError("need_runs 권한을 0700 으로 맞추지 못함")
        except BaseException:
            os.close(fd)
            raise
        return fd

    def save_snapshot(self, obj, generated_at, run_id):
        """실행 1번 = 파일 1개 (이름에 실행 시각과 run_id 가 들어가 다른 실행을 덮어쓰지 않는다) → 경로 반환.
        임시 파일(O_EXCL|O_NOFOLLOW, fchmod 0600 확인 뒤에만 내용 기록) → fsync → 같은 디렉터리 FD 안에서 rename.
        폴더 0700·파일 0600 을 못 맞추면 내용(구성 금액)을 쓰지 않고 OSError — 호출자가 잡는다 (발송과 무관)."""
        name = self.snapshot_name(generated_at, run_id)
        data = (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        dfd = self._open_snap_dir(create=True)
        try:
            tmp = ".tmp_%s" % name
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, SNAP_FILE_MODE, dir_fd=dfd)
            try:
                try:
                    os.fchmod(fd, SNAP_FILE_MODE)          # umask 와 무관하게 0600
                    if stat.S_IMODE(os.fstat(fd).st_mode) != SNAP_FILE_MODE:
                        raise PermissionError("스냅샷 파일 권한을 0600 으로 맞추지 못함")
                    view = memoryview(data)
                    while view:
                        n = os.write(fd, view)
                        view = view[n:]
                    os.fsync(fd)
                finally:
                    os.close(fd)
                os.replace(tmp, name, src_dir_fd=dfd, dst_dir_fd=dfd)
            except BaseException:
                try:
                    os.unlink(tmp, dir_fd=dfd)
                except OSError:
                    pass
                raise
        finally:
            os.close(dfd)
        return os.path.join(self.snap_dir, name)

    @staticmethod
    def _own_snapshot(dfd, name):
        """dir_fd 안의 name 이 스냅샷 형식(fullmatch)의 일반 파일(링크 아님)이면 (날짜, (dev, ino)), 아니면 None."""
        m = _SNAP_RE.fullmatch(name)
        if not m:
            return None
        try:
            st = os.stat(name, dir_fd=dfd, follow_symlinks=False)
        except OSError:
            return None
        if not stat.S_ISREG(st.st_mode):
            return None
        return m.group(1), (st.st_dev, st.st_ino)

    def _unlink_own(self, dfd, name, ident):
        """삭제 직전 재검증: 이름 형식·일반 파일·같은 파일(dev, ino)일 때만 dir_fd 기준으로 지운다."""
        again = self._own_snapshot(dfd, name)
        if again is None or again[1] != ident:
            return False
        try:
            os.unlink(name, dir_fd=dfd)
            return True
        except OSError:
            return False

    def prune_snapshots(self, today, days=SNAP_RETENTION_DAYS, max_files=SNAP_MAX_FILES):
        """need_runs/ 의 스냅샷 파일만 정리: 날짜(UTC)가 today − days 보다 이전이면 지우고, 남은 것이 max_files 를 넘으면
        이름순(=시각순)으로 오래된 것부터 지운다. 이름 형식이 다른 파일·폴더·링크는 건드리지 않는다.
        need_runs 자체가 링크·파일이면 아무것도 지우지 않는다 (0). → 지운 개수."""
        import datetime as dt
        limit = (dt.date.fromisoformat(today) - dt.timedelta(days=days)).isoformat()
        try:
            dfd = self._open_snap_dir(create=False)
        except OSError:
            return 0
        try:
            keep, removed = [], 0
            for n in sorted(os.listdir(dfd)):
                own = self._own_snapshot(dfd, n)
                if own is None:
                    continue
                if own[0] < limit:
                    removed += self._unlink_own(dfd, n, own[1])
                else:
                    keep.append((n, own[1]))
            for n, ident in keep[:max(0, len(keep) - max_files)]:
                removed += self._unlink_own(dfd, n, ident)
            return removed
        finally:
            os.close(dfd)

    # sent 마커
    def _marker(self, date, kind):
        return os.path.join(self.sent_dir, "%s.%s" % (date, kind))

    def is_sent(self, date, kind):
        return os.path.exists(self._marker(date, kind))

    def mark_sent(self, date, kind):
        self.ensure()
        with open(self._marker(date, kind), "w") as f:
            f.write("sent\n")

    def unmark_sent(self, date, kind):
        try:
            os.unlink(self._marker(date, kind))
        except FileNotFoundError:
            pass

    # 상태 (null_reissue_streak)
    def load_state(self):
        s = read_json(self.state_path, None) or {}
        s.setdefault("null_reissue_streak", 0)  # 초기값 0 (Q6)
        s.setdefault("streak_alerted", False)
        s.setdefault("last_streak_date", None)
        return s

    def save_state(self, s):
        self.ensure()
        atomic_write_json(self.state_path, s)

    # 보관 기간 정리
    def prune(self, today, days):
        import datetime as dt
        limit = (dt.date.fromisoformat(today) - dt.timedelta(days=days)).isoformat()
        removed = 0
        for d, ext in ((self.hist_dir, ".json"),):
            try:
                names = os.listdir(d)
            except OSError:
                continue
            for n in names:
                stem = n[:10]
                if _DATE_RE.match(stem) and stem < limit:
                    try:
                        os.unlink(os.path.join(d, n))
                        removed += 1
                    except OSError:
                        pass
        try:
            for n in os.listdir(self.sent_dir):
                stem = n[:10]
                if _DATE_RE.match(stem) and stem < limit:
                    os.unlink(os.path.join(self.sent_dir, n))
        except OSError:
            pass
        return removed
