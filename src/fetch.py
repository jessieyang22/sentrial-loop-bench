"""Download the first N parquet shards of nebius/SWE-agent-trajectories (CC-BY-4.0)."""
import sys, pathlib, urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
URL = "https://huggingface.co/api/datasets/nebius/SWE-agent-trajectories/parquet/default/train/%d.parquet"


def main(n=2):
    d = ROOT / "data/raw"
    d.mkdir(parents=True, exist_ok=True)
    for i in range(n):
        p = d / ("%d.parquet" % i)
        if p.exists():
            continue
        req = urllib.request.Request(URL % i, headers={"User-Agent": "research-bot admin@example.com"})
        with urllib.request.urlopen(req) as r, open(p, "wb") as f:
            f.write(r.read())
        print("saved", p)


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 2)
