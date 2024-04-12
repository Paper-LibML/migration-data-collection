# Migration Data Collection
A small BCC program for collecting migration data from the `can_migrate_task()` function using kprobes.

## How to run
You must have either:
- An environment with the appropriate kernel headers (5.4.0)
- A Linux v5.4.0 source tree

In order to install dependencies, clone this repository and run:
```shell
cd migration-data-collection
pip install -r requirements.txt
```
This will install all dependencies except for BCC. You must [install BCC](https://github.com/iovisor/bcc/blob/master/INSTALL.md#installing-bcc) manually in order to run this program. If you use a python virtual environment, you can add bcc to the installed packages by running:
```shell
cp -rf <bcc-src-dir>/build/src/python/bcc-python3/build/lib/bcc <your-python-venv>/lib/<python-version>/site-packages
```

Also, if your native kernel headers are not compatible with the kernel v5.4.0, you can make set a custom kernel source tree from which BCC includes headers by running:
```shell
export BCC_KERNEL_SOURCE <path-to-linux-src>
```

In order to run the program, you must log in as root, or have superuser privileges. The program can be run with the following options:
- `-o <output-file>` stores the output in `<output-file>`. If not specified, output defaults to `dump.out`
- `--console` prints in console each row written to the output file.

To begin data collection, run:

```shell
python can_migrate_trace.py
```