import multiprocessing

from dwgconv.cli import app

if __name__ == "__main__":
    multiprocessing.freeze_support()  # the batch pool re-launches this exe on Windows
    app()
