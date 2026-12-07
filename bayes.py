import os
import sys
import math
import argparse
import logging

# ---------------------------------------------------------------------------
# Feature engineering
# ---------------------------------------------------------------------------
# A raw instance from load_raw_data() looks like
#   [date(str), avg_t, max_t, min_t, avg_h, max_h, min_h, power]
# Each feature below maps a raw instance to one real number.

def _day_of_year(date):
    y, m, d = (int(v) for v in date.split("-"))
    days = [31, 29 if (y % 4 == 0 and y % 100 != 0) or y % 400 == 0 else 28,
            31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    return sum(days[:m - 1]) + d

FEATURES = {
    "avg_temp":   lambda x: x[1],
    "max_temp":   lambda x: x[2],
    "min_temp":   lambda x: x[3],
    "avg_hum":    lambda x: x[4],
    "max_hum":    lambda x: x[5],
    "min_hum":    lambda x: x[6],
    "power":      lambda x: x[7],
    # derived features
    "temp_range": lambda x: x[2] - x[3],                     # daily temperature range
    # Thom's discomfort index (temperature-humidity index) of the hottest part of
    # the day: DI = 0.81 T + 0.01 RH (0.99 T - 14.3) + 46.3  with T=max temp, RH=avg humidity
    "discomfort": lambda x: 0.81 * x[2] + 0.01 * x[4] * (0.99 * x[2] - 14.3) + 46.3,
    "season":     lambda x: -math.cos(2 * math.pi * (_day_of_year(x[0]) - 15) / 365),
                                                             # +1 mid-July, -1 mid-January
}

# Pre-defined feature sets compared in the report (see README / experiments.py)
FEATURE_SETS = {
    "A_temperature":    ["avg_temp", "max_temp", "min_temp"],
    "B_temp_power":     ["avg_temp", "max_temp", "min_temp", "power"],
    "C_all_raw":        ["avg_temp", "max_temp", "min_temp",
                         "avg_hum", "max_hum", "min_hum", "power"],
    "D_derived":        ["max_temp", "power", "season", "temp_range"],
    "E_discomfort":     ["discomfort"],
}

# Default configuration used by `python bayes.py -t ... -u ...`
# (chosen by 5x5-fold cross-validation on the training data only, see experiments.py)
DEFAULT_FEATURES = ["temp_range", "discomfort"]
DEFAULT_THRESHOLD = 0.0      # decide 1 if log P(1|x) - log P(0|x) > threshold
DEFAULT_VAR_SMOOTHING = 1e-2   # epsilon, relative to the largest feature variance

def extract(instance, features):
    return [FEATURES[f](instance) for f in features]

# ---------------------------------------------------------------------------
# Gaussian Naive Bayes
# ---------------------------------------------------------------------------

def training(instances, labels, features=None, threshold=None, var_smoothing=None):
    """Estimate every probability the Naive Bayes classifier needs.

    prior       P(y=c)        = N_c / N
    likelihood  P(x_i | y=c)  = N(x_i ; mu_{c,i}, sigma^2_{c,i} + eps)
        mu_{c,i}      = (1/N_c) * sum_{n: y_n=c} x_{n,i}
        sigma^2_{c,i} = (1/N_c) * sum_{n: y_n=c} (x_{n,i} - mu_{c,i})^2   (MLE)
        eps           = var_smoothing * max_i Var(x_i)  (prevents sigma^2 = 0)
    """
    features = list(features if features is not None else DEFAULT_FEATURES)
    threshold = DEFAULT_THRESHOLD if threshold is None else threshold
    var_smoothing = DEFAULT_VAR_SMOOTHING if var_smoothing is None else var_smoothing

    X = [extract(inst, features) for inst in instances]
    n, d = len(X), len(features)

    # epsilon is scaled by the largest overall feature variance (as in scikit-learn)
    max_var = 0.0
    for i in range(d):
        col = [row[i] for row in X]
        m = sum(col) / n
        max_var = max(max_var, sum((v - m) ** 2 for v in col) / n)
    eps = var_smoothing * max_var

    classes = sorted(set(labels))
    priors, means, variances = {}, {}, {}
    for c in classes:
        rows = [X[k] for k in range(n) if labels[k] == c]
        nc = len(rows)
        priors[c] = nc / n
        means[c], variances[c] = [], []
        for i in range(d):
            col = [r[i] for r in rows]
            mu = sum(col) / nc
            var = sum((v - mu) ** 2 for v in col) / nc
            means[c].append(mu)
            variances[c].append(var + eps)

    return {
        "features": features,
        "classes": classes,
        "priors": priors,
        "means": means,
        "variances": variances,
        "threshold": threshold,
    }

def log_gaussian(x, mu, var):
    # log of 1/sqrt(2*pi*var) * exp(-(x-mu)^2 / (2*var))
    return -0.5 * math.log(2 * math.pi * var) - (x - mu) ** 2 / (2 * var)

def log_joint(instance, parameters):
    """Return {c: log P(y=c) + sum_i log P(x_i | y=c)} (unnormalised log-posterior)."""
    x = extract(instance, parameters["features"])
    scores = {}
    for c in parameters["classes"]:
        s = math.log(parameters["priors"][c])
        for i, xi in enumerate(x):
            s += log_gaussian(xi, parameters["means"][c][i], parameters["variances"][c][i])
        scores[c] = s
    return scores

def score(instance, parameters):
    """log P(1|x) - log P(0|x)  (the evidence P(x) cancels out)."""
    s = log_joint(instance, parameters)
    return s.get(1, -math.inf) - s.get(0, -math.inf)

def predict(instance, parameters):
    return 1 if score(instance, parameters) > parameters["threshold"] else 0

# ---------------------------------------------------------------------------
# Skeleton code (unchanged except the zero-division guards in report())
# ---------------------------------------------------------------------------

def report(predictions, answers):
    if len(predictions) != len(answers):
        logging.error("The lengths of two arguments should be same")
        sys.exit(1)

    # accuracy
    correct = 0
    for idx in range(len(predictions)):
        if predictions[idx] == answers[idx]:
            correct += 1
    accuracy = round(correct / len(answers), 2) * 100

    # precision
    tp = 0
    fp = 0
    for idx in range(len(predictions)):
        if predictions[idx] == 1:
            if answers[idx] == 1:
                tp += 1
            else:
                fp += 1
    precision = round(tp / (tp + fp), 2) * 100 if tp + fp > 0 else 0.0

    # recall
    tp = 0
    fn = 0
    for idx in range(len(answers)):
        if answers[idx] == 1:
            if predictions[idx] == 1:
                tp += 1
            else:
                fn += 1
    recall = round(tp / (tp + fn), 2) * 100 if tp + fn > 0 else 0.0
    f1 = round((2 * tp / (2 * tp + fp + fn)) * 100, 1) if (2 * tp + fp + fn) > 0 else 0.0
    logging.info("f1: {:.1f}%".format(f1))

    logging.info("accuracy: {}%".format(accuracy))
    logging.info("precision: {}%".format(precision))
    logging.info("recall: {}%".format(recall))

def load_raw_data(fname):
    instances = []
    labels = []
    with open(fname, "r") as f:
        f.readline()
        for line in f:
            tmp = line.strip().split(", ")
            tmp[1] = float(tmp[1])
            tmp[2] = float(tmp[2])
            tmp[3] = float(tmp[3])
            tmp[4] = float(tmp[4])
            tmp[5] = int(tmp[5])
            tmp[6] = int(tmp[6])
            tmp[7] = float(tmp[7])
            tmp[8] = int(tmp[8])
            instances.append(tmp[:-1])
            labels.append(tmp[-1])
    return instances, labels

def run(train_file, test_file):
    # training phase
    instances, labels = load_raw_data(train_file)
    logging.debug("instances: {}".format(instances))
    logging.debug("labels: {}".format(labels))
    parameters = training(instances, labels)
    logging.info("features: {}".format(parameters["features"]))
    logging.info("threshold: {}".format(parameters["threshold"]))

    # testing phase
    instances, labels = load_raw_data(test_file)
    predictions = []
    for instance in instances:
        result = predict(instance, parameters)

        if result not in [0, 1]:
            logging.error("The result must be either 0 or 1")
            sys.exit(1)

        predictions.append(result)

    # report
    report(predictions, labels)

def command_line_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("-t", "--training", required=True, metavar="<file path to the training dataset>", help="File path of the training dataset", default="training.csv")
    parser.add_argument("-u", "--testing", required=True, metavar="<file path to the testing dataset>", help="File path of the testing dataset", default="testing.csv")
    parser.add_argument("-l", "--log", help="Log level (DEBUG/INFO/WARNING/ERROR/CRITICAL)", type=str, default="INFO")

    args = parser.parse_args()
    return args

def main():
    args = command_line_args()
    logging.basicConfig(level=args.log)

    if not os.path.exists(args.training):
        logging.error("The training dataset does not exist: {}".format(args.training))
        sys.exit(1)

    if not os.path.exists(args.testing):
        logging.error("The testing dataset does not exist: {}".format(args.testing))
        sys.exit(1)

    run(args.training, args.testing)

if __name__ == "__main__":
    main()
