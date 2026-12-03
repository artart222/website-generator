# Offline wheelhouse

Put the `.whl` files for `docker/requirements.txt` here to build the images
without reaching PyPI (or a mirror). Fill it on any machine that can:

```bash
python scripts/download_wheelhouse.py            # linux/amd64
python scripts/download_wheelhouse.py --arch arm64
```

When this folder contains wheels, the Dockerfile installs with
`--no-index --find-links docker/wheelhouse`. The wheels are not committed.
