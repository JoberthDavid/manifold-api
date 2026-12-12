from .base import *


DEBUG = True

# localhost sempre; outros (o IP da máquina na rede, por exemplo) pelo
# DJANGO_ALLOWED_HOSTS.
ALLOWED_HOSTS = [
    "localhost",
    "127.0.0.1",
    *ALLOWED_HOSTS,
]
