Setup And Operation
===================

Local venv setup
----------------

Create and activate a virtual environment, install dependencies, migrate the
database, and run the development server::

   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   python manage.py migrate
   python manage.py test
   python manage.py runserver

Docker setup
------------

Build and run the container from the project root::

   docker build -t news-app .
   docker run --rm -p 8000:8000 news-app

Secrets and configuration
-------------------------

Do not commit secrets to the public repository. For production-like runs, set
``DJANGO_SECRET_KEY`` and ``DJANGO_ALLOWED_HOSTS``. MariaDB can be enabled with
``DB_ENGINE=mariadb`` plus ``DB_NAME``, ``DB_USER``, ``DB_PASSWORD``,
``DB_HOST``, and ``DB_PORT``.
