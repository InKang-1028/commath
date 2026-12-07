"""Experiments for Project 2-1: feature-set comparison, hyperparameter tuning,
and automated feature selection.

All model selection is done with stratified k-fold cross-validation on the
TRAINING data only. The testing data is used only to report final numbers.

Usage:  python experiments.py
Output: figures/*.png and results/*.csv, plus a summary on stdout.
"""
import os
import csv
import random
import itertools

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

import bayes

K = 5
SEED = 2026
BASE_EPS = 1e-9      # variance smoothing used while selecting features / threshold
REPEATS = 5          # repeated stratified k-fold (5 x 5-fold) for a stabler estimate
FIG_DIR = "figures"
RES_DIR = "results"


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def metrics(pred, ans):
    tp = sum(1 for p, a in zip(pred, ans) if p == 1 and a == 1)
    fp = sum(1 for p, a in zip(pred, ans) if p == 1 and a == 0)
    fn = sum(1 for p, a in zip(pred, ans) if p == 0 and a == 1)
    acc = sum(1 for p, a in zip(pred, ans) if p == a) / len(ans)
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    return {"accuracy": acc, "precision": prec, "recall": rec, "f1": f1}


def stratified_folds(labels, k=K, seed=SEED):
    """Split indices into k folds keeping the class ratio in each fold."""
    rng = random.Random(seed)
    folds = [[] for _ in range(k)]
    for c in sorted(set(labels)):
        idx = [i for i, y in enumerate(labels) if y == c]
        rng.shuffle(idx)
        for j, i in enumerate(idx):
            folds[j % k].append(i)
    return folds


def cv_scores(X, y, folds, features, var_smoothing=BASE_EPS):
    """Out-of-fold log-posterior ratios for every training instance."""
    scores = [0.0] * len(y)
    for f in folds:
        test = set(f)
        tr_x = [X[i] for i in range(len(y)) if i not in test]
        tr_y = [y[i] for i in range(len(y)) if i not in test]
        params = bayes.training(tr_x, tr_y, features=features, var_smoothing=var_smoothing)
        for i in f:
            scores[i] = bayes.score(X[i], params)
    return scores


def cv_eval(X, y, folds, features, threshold=0.0, var_smoothing=BASE_EPS):
    """`folds` is a list of fold-splits (one per repeat); metrics are averaged."""
    total = {"accuracy": 0.0, "precision": 0.0, "recall": 0.0, "f1": 0.0}
    for split in folds:
        s = cv_scores(X, y, split, features, var_smoothing)
        m = metrics([1 if v > threshold else 0 for v in s], y)
        for k in total:
            total[k] += m[k] / len(folds)
    return total


def cv_threshold_curve(X, y, folds, features, ts):
    """Averaged CV metrics for every threshold in ts (scores computed once per repeat)."""
    oofs = [cv_scores(X, y, split, features, BASE_EPS) for split in folds]
    out = []
    for t in ts:
        total = {"accuracy": 0.0, "precision": 0.0, "recall": 0.0, "f1": 0.0}
        for o in oofs:
            m = metrics([1 if v > t else 0 for v in o], y)
            for k in total:
                total[k] += m[k] / len(oofs)
        out.append(total)
    return out


def test_eval(trX, trY, teX, teY, features, threshold=0.0, var_smoothing=BASE_EPS):
    params = bayes.training(trX, trY, features=features, threshold=threshold,
                            var_smoothing=var_smoothing)
    return metrics([bayes.predict(x, params) for x in teX], teY)


def plot_sweep(xs, rows, xlabel, title, fname, logx=False, mark=None):
    plt.figure(figsize=(6.4, 4.2))
    for key, style in [("accuracy", "-o"), ("precision", "-s"), ("recall", "-^"), ("f1", "-D")]:
        plt.plot(xs, [r[key] for r in rows], style, ms=4, label=key)
    if mark is not None:
        plt.axvline(mark, color="gray", ls="--", lw=1, label="selected")
    if logx:
        plt.xscale("log")
    plt.ylim(0, 1.02)
    plt.xlabel(xlabel)
    plt.ylabel("score")
    plt.title(title)
    plt.grid(alpha=0.3)
    plt.legend(loc="lower right", fontsize=8)
    plt.tight_layout()
    plt.savefig(os.path.join(FIG_DIR, fname), dpi=150)
    plt.close()


def write_csv(fname, header, rows):
    with open(os.path.join(RES_DIR, fname), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def fmt(m):
    return "acc {accuracy:.3f}  prec {precision:.3f}  rec {recall:.3f}  f1 {f1:.3f}".format(**m)


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main():
    os.makedirs(FIG_DIR, exist_ok=True)
    os.makedirs(RES_DIR, exist_ok=True)

    trX, trY = bayes.load_raw_data("training.csv")
    teX, teY = bayes.load_raw_data("testing.csv")
    folds = [stratified_folds(trY, seed=SEED + r) for r in range(REPEATS)]

    # ---------------- 1. hand-picked feature sets ------------------------
    # ---------------- 0. every feature on its own ------------------------
    print("=== 0. Single features (threshold 0) ===")
    single = []
    for f in bayes.FEATURES:
        p = bayes.training(trX, trY, features=[f], var_smoothing=BASE_EPS)
        cv = cv_eval(trX, trY, folds, [f])
        pred = [bayes.predict(x, p) for x in teX]
        te = metrics(pred, teY)
        tp = sum(1 for a, b in zip(pred, teY) if a == 1 and b == 1)
        fp = sum(1 for a, b in zip(pred, teY) if a == 1 and b == 0)
        kind = "derived" if f in ("temp_range", "discomfort", "season") else "raw"
        print("{:12s} CV  {}\n{:12s} TEST {}  (TP {}, FP {})".format(f, fmt(cv), "", fmt(te), tp, fp))
        single.append([f, kind,
                       "%.2f" % p["means"][0][0], "%.2f" % p["means"][1][0],
                       "%.2f" % p["variances"][0][0] ** 0.5, "%.2f" % p["variances"][1][0] ** 0.5]
                      + ["%.3f" % cv[k] for k in ("accuracy", "precision", "recall", "f1")]
                      + ["%.3f" % te[k] for k in ("accuracy", "precision", "recall", "f1")]
                      + [tp, fp])
    write_csv("single_features.csv",
              ["feature", "kind", "mean_0", "mean_1", "std_0", "std_1",
               "cv_acc", "cv_prec", "cv_rec", "cv_f1",
               "test_acc", "test_prec", "test_rec", "test_f1", "test_tp", "test_fp"], single)

    # features with F1 = 0 in both CV and test have no bar, so leave them out of the figure
    shown = [r for r in single if float(r[9]) > 0 or float(r[13]) > 0]
    plt.figure(figsize=(8, 4.2))
    w = 0.38
    xs = range(len(shown))
    plt.bar([x - w / 2 for x in xs], [float(r[9]) for r in shown], w, label="CV F1 (train)")
    plt.bar([x + w / 2 for x in xs], [float(r[13]) for r in shown], w, label="Test F1")
    plt.xticks(list(xs), [r[0] + ("*" if r[1] == "derived" else "") for r in shown],
               fontsize=8, rotation=30)
    plt.ylim(0, 1)
    plt.ylabel("F1")
    plt.title("Each feature on its own (* = derived, features with F1 = 0 omitted)")
    plt.legend(fontsize=8)
    plt.grid(axis="y", alpha=0.3)
    plt.tight_layout()
    plt.savefig(os.path.join(FIG_DIR, "single_features.png"), dpi=150)
    plt.close()

    print("\n=== 1. Feature sets (threshold 0) ===")
    rows = []
    for name, feats in bayes.FEATURE_SETS.items():
        cv = cv_eval(trX, trY, folds, feats)
        te = test_eval(trX, trY, teX, teY, feats)
        print("{:16s} CV  {}\n{:16s} TEST {}".format(name, fmt(cv), "", fmt(te)))
        rows.append([name, " ".join(feats)] +
                    ["%.3f" % cv[k] for k in ("accuracy", "precision", "recall", "f1")] +
                    ["%.3f" % te[k] for k in ("accuracy", "precision", "recall", "f1")])
    write_csv("feature_sets.csv",
              ["set", "features", "cv_acc", "cv_prec", "cv_rec", "cv_f1",
               "test_acc", "test_prec", "test_rec", "test_f1"], rows)

    # bar chart of feature sets (CV F1 and test F1)
    names = [r[0] for r in rows]
    plt.figure(figsize=(6.4, 4.2))
    w = 0.38
    xs = range(len(names))
    plt.bar([x - w / 2 for x in xs], [float(r[5]) for r in rows], w, label="CV F1 (train)")
    plt.bar([x + w / 2 for x in xs], [float(r[9]) for r in rows], w, label="Test F1")
    plt.xticks(list(xs), names, fontsize=8)
    plt.ylim(0, 1)
    plt.ylabel("F1")
    plt.title("Hand-picked feature sets (threshold = 0)")
    plt.legend(fontsize=8)
    plt.grid(axis="y", alpha=0.3)
    plt.tight_layout()
    plt.savefig(os.path.join(FIG_DIR, "feature_sets.png"), dpi=150)
    plt.close()

    # ---------------- 2. automated feature selection ----------------------
    print("\n=== 2. Exhaustive feature-subset search (5x5-fold CV F1) ===")
    all_feats = list(bayes.FEATURES.keys())
    results = []
    for r in range(1, len(all_feats) + 1):
        for combo in itertools.combinations(all_feats, r):
            m = cv_eval(trX, trY, folds, list(combo))
            results.append((m["f1"], -len(combo), combo, m))
    results.sort(reverse=True)   # best F1, then fewer features
    print("searched {} subsets".format(len(results)))
    for f1, _, combo, m in results[:10]:
        print("  {:45s} {}".format(",".join(combo), fmt(m)))
    write_csv("subset_search.csv", ["features", "n", "cv_acc", "cv_prec", "cv_rec", "cv_f1"],
              [[" ".join(c), len(c)] + ["%.3f" % m[k] for k in ("accuracy", "precision", "recall", "f1")]
               for _, _, c, m in results])
    best_feats = list(results[0][2])

    # greedy forward selection (cheaper alternative, for comparison)
    print("\n--- greedy forward selection ---")
    chosen, best_f1, path = [], -1.0, []
    while True:
        cand = [(cv_eval(trX, trY, folds, chosen + [f])["f1"], f)
                for f in all_feats if f not in chosen]
        if not cand:
            break
        f1, f = max(cand)
        if f1 <= best_f1:
            break
        chosen.append(f)
        best_f1 = f1
        path.append((list(chosen), f1))
        print("  + {:12s} -> CV F1 {:.3f}".format(f, f1))
    plt.figure(figsize=(6.4, 4.2))
    plt.plot(range(1, len(path) + 1), [p[1] for p in path], "-o")
    plt.xticks(range(1, len(path) + 1), ["+" + p[0][-1] for p in path], fontsize=8)
    plt.ylabel("CV F1")
    plt.ylim(0, 1)
    plt.title("Greedy forward feature selection")
    plt.grid(alpha=0.3)
    plt.tight_layout()
    plt.savefig(os.path.join(FIG_DIR, "forward_selection.png"), dpi=150)
    plt.close()

    # best F1 per subset size
    by_size = {}
    for f1, negn, combo, m in results:
        by_size[-negn] = max(by_size.get(-negn, 0), f1)
    plt.figure(figsize=(6.4, 4.2))
    sizes = sorted(by_size)
    plt.plot(sizes, [by_size[s] for s in sizes], "-o")
    plt.xlabel("number of features")
    plt.ylabel("best CV F1")
    plt.ylim(0, 1)
    plt.title("Exhaustive search: best subset of each size")
    plt.grid(alpha=0.3)
    plt.tight_layout()
    plt.savefig(os.path.join(FIG_DIR, "subset_size.png"), dpi=150)
    plt.close()

    # ---------------- 3. hyperparameter: decision threshold ----------------
    print("\n=== 3. Threshold sweep (features = {}) ===".format(best_feats))
    ts = [x / 2 for x in range(-20, 21)]          # -10 .. 10
    cv_rows = cv_threshold_curve(trX, trY, folds, best_feats, ts)
    best_t = max(zip(ts, cv_rows), key=lambda p: (p[1]["f1"], -abs(p[0])))[0]
    plot_sweep(ts, cv_rows, "threshold t  (predict 1 if log P(1|x) - log P(0|x) > t)",
               "Threshold sweep - 5x5-fold CV on training", "threshold_cv.png", mark=best_t)
    te_rows = [test_eval(trX, trY, teX, teY, best_feats, threshold=t) for t in ts]
    plot_sweep(ts, te_rows, "threshold t", "Threshold sweep - testing data",
               "threshold_test.png", mark=best_t)
    write_csv("threshold.csv", ["t", "cv_acc", "cv_prec", "cv_rec", "cv_f1",
                                "test_acc", "test_prec", "test_rec", "test_f1"],
              [[t] + ["%.3f" % c[k] for k in ("accuracy", "precision", "recall", "f1")]
               + ["%.3f" % e[k] for k in ("accuracy", "precision", "recall", "f1")]
               for t, c, e in zip(ts, cv_rows, te_rows)])
    print("best threshold by CV F1: {}".format(best_t))

    # threshold sweep for every hand-picked set (CV F1 only)
    plt.figure(figsize=(6.4, 4.2))
    for name, feats in list(bayes.FEATURE_SETS.items()) + [("auto-selected", best_feats)]:
        plt.plot(ts, [m["f1"] for m in cv_threshold_curve(trX, trY, folds, feats, ts)],
                 "-", lw=2 if name == "auto-selected" else 1.2, label=name)
    plt.xlabel("threshold t")
    plt.ylabel("CV F1")
    plt.ylim(0, 1)
    plt.title("CV F1 vs threshold for each feature set")
    plt.grid(alpha=0.3)
    plt.legend(fontsize=8)
    plt.tight_layout()
    plt.savefig(os.path.join(FIG_DIR, "threshold_by_set.png"), dpi=150)
    plt.close()

    # ---------------- 4. hyperparameter: variance smoothing ----------------
    print("\n=== 4. Variance smoothing sweep ===")
    eps = [10 ** e for e in range(-9, 1)]
    cv_rows = [cv_eval(trX, trY, folds, best_feats, threshold=best_t, var_smoothing=e) for e in eps]
    best_eps = max(zip(eps, cv_rows), key=lambda p: (round(p[1]["f1"], 6), -p[0]))[0]
    plot_sweep(eps, cv_rows, "variance smoothing (eps / max feature variance)",
               "Variance smoothing - 5x5-fold CV on training", "var_smoothing_cv.png",
               logx=True, mark=best_eps)
    te_rows = [test_eval(trX, trY, teX, teY, best_feats, threshold=best_t, var_smoothing=e) for e in eps]
    plot_sweep(eps, te_rows, "variance smoothing (eps / max feature variance)",
               "Variance smoothing - testing data", "var_smoothing_test.png",
               logx=True, mark=best_eps)
    write_csv("var_smoothing.csv", ["eps", "cv_acc", "cv_prec", "cv_rec", "cv_f1",
                                    "test_acc", "test_prec", "test_rec", "test_f1"],
              [["%.0e" % e] + ["%.3f" % c[k] for k in ("accuracy", "precision", "recall", "f1")]
               + ["%.3f" % t[k] for k in ("accuracy", "precision", "recall", "f1")]
               for e, c, t in zip(eps, cv_rows, te_rows)])
    print("best var_smoothing by CV F1: {:.0e}".format(best_eps))
    for e, m in zip(eps, cv_rows):
        print("  eps {:8.0e}  {}".format(e, fmt(m)))

    # ---------------- 5. final ------------------------------------------
    print("\n=== 5. Final model ===")
    final_cv = cv_eval(trX, trY, folds, best_feats, threshold=best_t, var_smoothing=best_eps)
    final_te = test_eval(trX, trY, teX, teY, best_feats, threshold=best_t, var_smoothing=best_eps)
    print("features  : {}".format(best_feats))
    print("threshold : {}".format(best_t))
    print("var_smoothing : {:.0e}".format(best_eps))
    print("CV   {}".format(fmt(final_cv)))
    print("TEST {}".format(fmt(final_te)))


if __name__ == "__main__":
    main()
