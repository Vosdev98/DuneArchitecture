import sys

from core.registry import load_features


def main(args: list[str]) -> int:
    features = load_features()
    if args and args[0] in features:
        return features[args[0]].run(args[1:])
    for name, feature in features.items():
        print(f"{name}: {feature.summary}")
    return 1 if args else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
