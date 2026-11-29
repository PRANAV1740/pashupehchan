"""Reproducible nose-print identification evaluation (WS3).

    python -m noseprint_eval.synthetic --out data/synth          # pipeline smoke data
    python -m noseprint_eval.run --manifest data/synth/manifest.csv --out reports/eval

Protocol (see docs/noseprint-data-protocol.md):
* splits are by ANIMAL (research id), never by image, so one animal's photos
  never appear in two splits; a separate set of animals is held out entirely as
  UNKNOWN animals;
* gallery = an animal's first capture session; probes = its OTHER sessions
  (near-identical burst shots from one session are never used as probes of that
  same session);
* thresholds are calibrated on the VALIDATION split only and then applied,
  unchanged, to the TEST split and the unknown set;
* identification is simulated within small households (default 5 animals), as
  in the app.

Results on synthetic data prove the pipeline only; they are NOT an accuracy claim.
"""
