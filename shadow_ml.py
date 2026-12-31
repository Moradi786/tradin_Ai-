"""Forward-only model comparison. No dependency from signal delivery to this job."""

import asyncio
import json
import logging
import math
import os
import sys
import tempfile
import time

log = logging.getLogger(__name__)
NAMES = ("XGBoost", "LightGBM", "CatBoost", "LogisticRegression")
BASE = """SELECT 's:'||id AS k,kind AS strategy,symbol,direction,ts AS seen,
 price AS px,0 AS risk,result_4h AS outcome FROM signals"""
PAPER = """CASE WHEN result IS NULL THEN NULL WHEN net_r>0 THEN 'WIN'
 WHEN net_r<0 THEN 'LOSS' ELSE 'FLAT' END"""


def source(v7, v99):
    sql = BASE
    if v7:
        sql += f""" UNION ALL SELECT '7:'||symbol||':'||direction||':'||setup_ms,
        'V7',symbol,direction,observed,entry,abs(entry-stop)/entry,{PAPER} FROM v7_setups"""
    if v99:
        sql += f""" UNION ALL SELECT '99:'||symbol||':'||model||':'||setup_time,
        'V99:'||model,symbol,'SHORT',observed,reference,abs(reference-stop)/reference,
        {PAPER} FROM v99_setups"""
    return "(" + sql + ")"


async def init(db, now):
    await db("CREATE TABLE IF NOT EXISTS ml_epoch(id INTEGER PRIMARY KEY, start REAL)")
    await db("INSERT OR IGNORE INTO ml_epoch VALUES(1,?)", [now])
    await db("""CREATE TABLE IF NOT EXISTS ml_labels(
        seq INTEGER PRIMARY KEY,k TEXT UNIQUE,strategy TEXT,symbol TEXT,direction TEXT,
        seen REAL,px REAL,risk REAL,y INTEGER)""")
    await db("""CREATE TABLE IF NOT EXISTS ml_forecasts(
        k TEXT PRIMARY KEY,batch INTEGER,created REAL,p0 REAL,p1 REAL,p2 REAL,p3 REAL)""")
    return float((await db("SELECT start FROM ml_epoch WHERE id=1"))[0][0])


async def collect(db, src, start):
    await db(
        f"""INSERT OR IGNORE INTO ml_labels(k,strategy,symbol,direction,seen,px,risk,y)
        SELECT k,strategy,symbol,direction,seen,px,risk,outcome='WIN' FROM {src}
        WHERE seen>? AND outcome IN ('WIN','LOSS') AND px>0
        AND k NOT IN (SELECT k FROM ml_labels) ORDER BY seen,k""",
        [start],
    )
    return int((await db("SELECT count(*) FROM ml_labels"))[0][0])


async def stats(db):
    fields = ",".join(f"avg((p{i}>=0.5)=y),avg((p{i}-y)*(p{i}-y))" for i in range(4))
    rows = await db(f"""SELECT strategy,count(*),{fields}
        FROM ml_forecasts JOIN ml_labels USING(k) GROUP BY strategy""")
    return {
        s: {
            "tested": int(n),
            **{
                name: {"accuracy": float(v[i * 2]), "brier": float(v[i * 2 + 1])}
                for i, name in enumerate(NAMES)
            },
        }
        for s, n, *v in rows
    }


def features(row):
    strategy, symbol, direction, seen, px, risk = row
    hour = float(seen) * math.tau / 86400
    return {
        "strategy": strategy,
        "symbol": symbol,
        "side": direction or "unknown",
        "sin": math.sin(hour),
        "cos": math.cos(hour),
        "log_price": math.log(float(px)),
        "risk": float(risk or 0),
    }


def model(i):
    if i == 0:
        from xgboost import XGBClassifier

        return XGBClassifier(n_jobs=1, n_estimators=40, max_depth=3, random_state=42)
    if i == 1:
        from lightgbm import LGBMClassifier

        return LGBMClassifier(
            n_jobs=1,
            n_estimators=40,
            num_leaves=7,
            min_child_samples=5,
            verbosity=-1,
            random_state=42,
        )
    if i == 2:
        from catboost import CatBoostClassifier

        return CatBoostClassifier(
            iterations=40,
            depth=3,
            thread_count=1,
            verbose=False,
            allow_writing_files=False,
            random_seed=42,
        )
    from sklearn.linear_model import LogisticRegression

    return LogisticRegression(max_iter=500)


def child():
    import pickle

    from sklearn.feature_extraction import DictVectorizer

    i, path = sys.argv[1:]
    rows = json.load(sys.stdin)
    estimator = model(int(i))
    if rows[0][0] == "fit":
        data = rows[1:]
        vec = DictVectorizer(sparse=False)
        x = vec.fit_transform([features(r[:-1]) for r in data])
        estimator.fit(x, [int(r[-1]) for r in data])
        with open(path, "wb") as f:
            pickle.dump((vec, estimator), f)
    else:
        with open(path, "rb") as f:
            vec, estimator = pickle.load(f)
        x = vec.transform([features(r) for r in rows[1:]])
        print(json.dumps(estimator.predict_proba(x)[:, 1].tolist()))


async def run_models(folder, n, mode, data):
    env = dict(
        os.environ, OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1"
    )
    payload = json.dumps([[mode], *data]).encode()
    predictions = []
    for i, name in enumerate(NAMES):
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            __file__,
            str(i),
            f"{folder}/{n}-{i}",
            env=env,
            stdin=-1,
            stdout=-1,
        )
        try:
            out, _ = await asyncio.wait_for(process.communicate(payload), 180)
        finally:
            if process.returncode is None:
                process.kill()
                await process.wait()
        if process.returncode:
            raise RuntimeError(name + " worker failed")
        if mode == "predict":
            predictions.append(json.loads(out.splitlines()[-1]))
    return list(zip(*predictions))


async def cycle(db, src, start, folder, state):
    count = await collect(db, src, start)
    last = count // 50 * 50
    for n in range(state["n"] + 50, last + 1, 50):
        data = []
        for offset in range(0, n, 250):
            data.extend(
                await db(
                    """SELECT strategy,symbol,direction,seen,px,risk,y
                FROM ml_labels ORDER BY seq LIMIT ? OFFSET ?""",
                    [min(250, n - offset), offset],
                )
            )
        if len(data) != n:
            raise ValueError("incomplete training batch")
        if len({int(r[-1]) for r in data}) < 2:
            state["n"] = n
            continue
        await run_models(folder, n, "fit", data)
        old = state.get("active")
        state.update(n=n, active=n, ready=time.time())
        if old:
            for i in range(4):
                os.remove(f"{folder}/{old}-{i}")
    if "active" not in state:
        return
    pending = await db(
        f"""SELECT k,strategy,symbol,direction,seen,px,risk FROM {src}
        WHERE seen>? AND outcome IS NULL AND px>0 AND k NOT IN (SELECT k FROM ml_forecasts)
        AND k NOT IN (SELECT k FROM ml_labels) ORDER BY seen LIMIT 100""",
        [state["ready"]],
    )
    if pending:
        scores = await run_models(
            folder, state["active"], "predict", [r[1:] for r in pending]
        )
        for (key, *_), probs in zip(pending, scores, strict=True):
            await db(
                f"""INSERT OR IGNORE INTO ml_forecasts SELECT k,?,?,?,?,?,?
                FROM {src} WHERE k=? AND outcome IS NULL""",
                [state["active"], time.time(), *probs, key],
            )


async def worker():
    import tracker
    import v7_tracker
    import v99_shadow

    if not tracker.TRACKING_ENABLED:
        log.warning("Shadow ML disabled: tracker unavailable")
        return

    async def db(sql, args=None):
        rows = await tracker._execute(sql, args)
        if rows is None:
            raise RuntimeError("ML database unavailable")
        return rows

    epoch = time.time()
    start = None
    state = {"n": 0}
    report = 0
    with tempfile.TemporaryDirectory() as folder:
        while True:
            try:
                if start is None:
                    start = await init(db, epoch)
                    count = int((await db("SELECT count(*) FROM ml_labels"))[0][0])
                    state["n"] = max(0, count // 50 * 50 - 50)
                await cycle(
                    db,
                    source(v7_tracker._ready, v99_shadow._ready),
                    start,
                    folder,
                    state,
                )
                if time.time() > report:
                    log.info(
                        "Shadow ML trained=%s stats=%s",
                        state.get("active", 0),
                        await stats(db),
                    )
                    report = time.time() + 3600
            except Exception:
                log.exception("Shadow ML failed; retrying independently")
            await asyncio.sleep(60)


if __name__ == "__main__":
    child()
