"""The first file the installed app runs."""
import multiprocessing

from desktop.app import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
