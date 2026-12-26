import sys
import time


def compute(kind: str, units: int):
    if kind == "delay":
        time.sleep(units / 1000)
        return units
    if kind == "squares":
        return sum(i * i for i in range(units * 1000))
    raise SystemExit(1)


if __name__ == "__main__":
    print(compute(sys.argv[1], int(sys.argv[2])))
