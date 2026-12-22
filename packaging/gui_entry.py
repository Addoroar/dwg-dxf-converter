import multiprocessing

from dwgconv.gui import main

if __name__ == "__main__":
    multiprocessing.freeze_support()  # Convert uses the same process pool as the CLI
    main()
