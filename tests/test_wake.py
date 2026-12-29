from Taurus.helper import build_taurus


def main():
    taurus = build_taurus()

    taurus.firestick.connect()
    taurus.firestick.home()


if __name__ == "__main__":
    main()