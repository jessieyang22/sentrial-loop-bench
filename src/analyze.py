import sys, glob, json, pathlib
import pyarrow.parquet as pq
import pandas as pd
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from loops import steps_from_trajectory, detect, DETECTORS

ROOT = pathlib.Path(__file__).resolve().parents[1]


def rows():
    for f in sorted(glob.glob(str(ROOT / "data/raw/*.parquet"))):
        pf = pq.ParquetFile(f)
        for batch in pf.iter_batches(batch_size=200):
            for r in batch.to_pylist():
                yield r


def main():
    recs = []
    for r in rows():
        steps = steps_from_trajectory(r["trajectory"])
        sig = detect(steps)
        rec = dict(instance_id=r["instance_id"], model=r["model_name"], resolved=bool(r["target"]),
                   exit_status=r["exit_status"], n_steps=len(steps))
        for k in DETECTORS:
            rec[k] = sig.get(k, -1)
        recs.append(rec)
    df = pd.DataFrame(recs)
    df.to_csv(ROOT / "results/per_trajectory.csv", index=False)
    summarize(df)


def summarize(df):
    out = []
    base = df.resolved.mean()
    out.append(dict(detector="(all)", flagged=len(df), flag_rate=1.0, resolved_if_flagged=base,
                    resolved_if_not=base, fail_precision=1 - base, fail_recall=1.0,
                    steps_saved_pct_of_failed=0.0, resolved_killed_pct=0.0))
    failed_steps = df.loc[~df.resolved, "n_steps"].sum()
    anyflag = (df[list(DETECTORS)] >= 0).any(axis=1)
    cols = list(DETECTORS) + ["ANY"]
    for k in cols:
        if k == "ANY":
            fl = anyflag
            first = df[list(DETECTORS)].where(df[list(DETECTORS)] >= 0).min(axis=1)
        else:
            fl = df[k] >= 0
            first = df[k].where(df[k] >= 0)
        f_fail = fl & ~df.resolved
        # steps a kill-on-first-signal policy would have saved in failed runs
        saved = (df.n_steps - 1 - first)[f_fail].sum()
        out.append(dict(detector=k, flagged=int(fl.sum()), flag_rate=fl.mean(),
                        resolved_if_flagged=df.resolved[fl].mean(), resolved_if_not=df.resolved[~fl].mean(),
                        fail_precision=1 - df.resolved[fl].mean(), fail_recall=f_fail.sum() / (~df.resolved).sum(),
                        steps_saved_pct_of_failed=100 * saved / failed_steps,
                        resolved_killed_pct=100 * (fl & df.resolved).sum() / df.resolved.sum()))
    s = pd.DataFrame(out).round(4)
    s.to_csv(ROOT / "results/detector_summary.csv", index=False)
    print(s.to_string(index=False))
    print("\nTrajectories", len(df), "resolved", round(base, 4), "median steps", df.n_steps.median())
    print("\nBy exit status (ANY flag):")
    df["any"] = anyflag
    g = df.groupby("exit_status").agg(n=("any", "size"), flagged=("any", "mean"), resolved=("resolved", "mean"))
    print(g.round(3).to_string())
    g.round(4).to_csv(ROOT / "results/by_exit_status.csv")
    print("\nBy model:")
    g2 = df.groupby("model").agg(n=("any", "size"), flagged=("any", "mean"), resolved=("resolved", "mean"))
    print(g2.round(3).to_string())
    g2.round(4).to_csv(ROOT / "results/by_model.csv")
    # steps of failed runs: where are signals located
    print("\nMedian n_steps flagged vs not:", df.n_steps[anyflag].median(), df.n_steps[~anyflag].median())
    # length-matched control: compare among runs with n_steps>=20
    long = df[df.n_steps >= 20]
    print("Among >=20 step runs: resolved flagged %.3f vs unflagged %.3f (n=%d)" % (
        long.resolved[long["any"]].mean(), long.resolved[~long["any"]].mean(), len(long)))


if __name__ == "__main__":
    main()


def prefix_test(df, cut_steps=(10, 15, 20, 30)):
    """No-leakage test: among runs still going at step c, does a signal that fired by step c
    predict failure better than the unflagged runs? Also what a kill at the signal would save."""
    rows = []
    sig_cols = list(DETECTORS)
    first = df[sig_cols].where(df[sig_cols] >= 0).min(axis=1)
    for c in cut_steps:
        alive = df.n_steps > c
        fl = alive & (first <= c)
        un = alive & ~(first <= c)
        rows.append(dict(cut_step=c, alive=int(alive.sum()), flagged=int(fl.sum()),
                         resolved_flagged=df.resolved[fl].mean(), resolved_unflagged=df.resolved[un].mean(),
                         remaining_steps_median_flagged=(df.n_steps - c)[fl].median(),
                         remaining_steps_median_unflagged=(df.n_steps - c)[un].median()))
    t = pd.DataFrame(rows).round(4)
    t.to_csv(ROOT / "results/prefix_test.csv", index=False)
    print("\nPrefix (no leakage) test:\n" + t.to_string(index=False))
    # length-bucket stratification
    bins = [0, 10, 20, 30, 40, 60, 1000]
    b = pd.cut(df.n_steps, bins)
    anyf = (df[sig_cols] >= 0).any(axis=1)
    s = df.assign(b=b, flagged=anyf).groupby(["b", "flagged"], observed=True).resolved.agg(["size", "mean"]).round(4)
    s.to_csv(ROOT / "results/by_length_bucket.csv")
    print("\nBy length bucket x flagged:\n" + s.to_string())


if __name__ == "__main__":
    prefix_test(pd.read_csv(ROOT / "results/per_trajectory.csv"))
