# News Application Documentation

## Project Summary

This project is a Django news application for independent journalists, curated publishers, editors, and readers. Journalists create articles and newsletters, editors review and approve submitted articles, and readers consume approved content from publications or individual journalists they subscribe to.

The implementation aligns with the capstone brief by providing:

- A Django web interface for registration, login, role dashboards, article browsing, article creation, article editing/deletion, newsletter browsing, newsletter editing/deletion, publisher creation, reader subscriptions, and editor review.
- A custom user model with Reader, Journalist, and Editor roles plus automatic Django group assignment.
- Normalized models for users, publishers, articles, newsletters, reader subscriptions, and approval logs.
- RESTful API endpoints built with Django REST Framework and token authentication.
- Email notification to subscribers when an editor approves an article.
- Internal REST logging to `/api/approved/` when an article is approved.
- Automated unit tests for API access, role authorization, subscriptions, article/newsletter workflows, registration, dashboards, and approval side effects.
- MariaDB-ready settings using environment variables, with SQLite retained as a local/test fallback.
- Submission artefacts in both Markdown and Word formats, plus sequence diagram images and a Postman collection.

## Documentation Index

| File | Purpose |
|---|---|
| `docs/assignment_compliance.md` / `.docx` | Requirement-by-requirement compliance matrix against the assignment PDF. |
| `docs/requirements.md` / `.docx` | Functional and non-functional requirements derived from the brief. |
| `docs/architecture.md` / `.docx` | System architecture, application layers, and design decisions. |
| `docs/database_design.md` / `.docx` | Normalized data model, entity descriptions, and relationships. |
| `docs/api_reference.md` / `.docx` | REST API endpoints, auth, payloads, and role restrictions. |
| `docs/authentication_and_roles.md` / `.docx` | Role model, group permissions, and access-control rules. |
| `docs/sequence_diagrams.md` / `.docx` | Description of included sequence diagram images. |
| `docs/testing_guide.md` / `.docx` | Automated and manual testing guidance. |
| `docs/setup_and_operations.md` / `.docx` | Environment setup, MariaDB configuration, migrations, and run commands. |
| `docs/news_app.postman_collection.json` | Postman-compatible local API acceptance collection. |

## User Roles

| Role | Summary |
|---|---|
| Reader | Views approved articles and newsletters. Can subscribe to publishers and journalists. |
| Journalist | Creates articles and newsletters. Can edit/delete articles and newsletters they created. |
| Editor | Reviews and approves articles. Can create publishers and edit/delete any article or newsletter. |

## Core Workflows

### Reader Content Access

Readers can view approved articles and newsletters. The reader dashboard links to newsletter browsing and subscription management. Through the API, `/api/articles/subscribed/` returns approved articles from publishers or journalists that the reader follows.

### Journalist Submission and Management

Journalists submit article drafts from the web UI or API. New articles are unapproved by default. Journalists can edit or delete articles and newsletters they created. If a journalist selects a publisher, model and serializer validation require that the journalist is affiliated with that publisher.

### Editor Approval and Publisher Management

Editors review pending articles at `/review/articles/`. Editors can create publishers at `/publishers/new/`, approve pending articles, and edit/delete any article or newsletter.

### Approval Notification and Logging

The shared `approve_article()` service updates article approval fields and emits a custom signal. The signal emails subscribers to the article publisher or author and posts the approval payload to `/api/approved/`, where it is stored in `ApprovedArticleLog`.

## API Overview

| Endpoint | Methods | Purpose |
|---|---|---|
| `/api/login/` | `POST` | Obtain auth token. |
| `/api/token/` | `POST` | Obtain auth token. |
| `/api/articles/` | `GET`, `POST` | List approved articles or create article as journalist. |
| `/api/articles/subscribed/` | `GET` | List approved articles from reader subscriptions. |
| `/api/articles/<id>/` | `GET`, `PUT`, `PATCH`, `DELETE` | Retrieve, update, or delete an article subject to role rules. |
| `/api/articles/<id>/approve/` | `POST` | Approve article as editor. |
| `/api/newsletters/` | `GET`, `POST` | List or create newsletters. |
| `/api/newsletters/<id>/` | `GET`, `PUT`, `PATCH`, `DELETE` | Retrieve, update, or delete newsletters subject to role rules. |
| `/api/publishers/` | `GET` | List publishers. |
| `/api/users/` | `GET` | List users for authenticated clients. |
| `/api/approved/` | `POST` | Internal approval log endpoint. |

## Common Commands

Create and run the application with a local virtual environment:

```zsh
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py test
python manage.py runserver
```

Run with MariaDB:

```zsh
DB_ENGINE=mariadb DB_NAME=news_app DB_USER=admin DB_PASSWORD=<your-password> DB_HOST=127.0.0.1 DB_PORT=3306 python manage.py migrate
DB_ENGINE=mariadb DB_NAME=news_app DB_USER=admin DB_PASSWORD=<your-password> DB_HOST=127.0.0.1 DB_PORT=3306 python manage.py runserver
```

Run with Docker:

```zsh
docker build -t news-app .
docker run --rm -p 8000:8000 news-app
```

Generate Sphinx documentation:

```zsh
sphinx-build -b html docs/source docs/build/html
```

## Public Repo Safety

Do not commit production passwords, access tokens, database credentials, or a production Django secret key. Configure sensitive values with environment variables instead:

```zsh
DJANGO_SECRET_KEY=<your-secret-key>
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1,<your-domain>
DB_ENGINE=mariadb
DB_NAME=<your-db-name>
DB_USER=<your-db-user>
DB_PASSWORD=<your-db-password>
DB_HOST=<your-db-host>
DB_PORT=3306
```

The committed defaults are for local development only. Reviewers can run the project with SQLite without providing database secrets.

## Verification Status

The project has been checked with:

```text
python manage.py check
python manage.py test
```

The automated suite covers the assignment requirements, including role access, subscribed article filtering, journalist creation, editor approval/deletion, newsletter behavior, registration dashboards, web management workflows, and mocked email/internal API integrations.
