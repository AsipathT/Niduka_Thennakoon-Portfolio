# Niduka Thennakoon | Portfolio

Personal portfolio built with Flask, Jinja2, HTML, CSS, and JavaScript.

## Run locally

```powershell
python -m venv venv
venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python app.py
```

Open `http://127.0.0.1:5000`. Keep `.env` local; never commit secrets.

## Deploy on Render

1. Push this repository to GitHub.
2. In Render, choose **New → Web Service** and connect the repository.
3. Use the settings in `render.yaml` (Python runtime, Free plan, build and start commands).
4. Add the values for the `sync: false` environment variables in the Render dashboard.
5. Deploy and check the home page, a project page, `/cv`, `/sitemap.xml`, and `/robots.txt`.

The current contact implementation uses SMTP. It reads the SMTP environment variables listed below. `BREVO_API_KEY` and `MAIL_SENDER` are declared in `render.yaml` as requested but are not consumed by the current mailer.

### Required environment variable names

- `SECRET_KEY`
- `BREVO_API_KEY`
- `MAIL_SENDER`
- `MAIL_RECIPIENT`
- `MAIL_SERVER`
- `MAIL_PORT`
- `MAIL_USE_TLS`
- `MAIL_USERNAME`
- `MAIL_PASSWORD`
- `TRUST_PROXY`

Keep `FLASK_DEBUG` unset in production. Render's manifest sets `TRUST_PROXY=true`.

## Production self-check

After installing requirements, run:

```powershell
python check_prod.py
```

The self-check starts the Flask WSGI app with debug mode disabled, checks production routes and response content, and exits nonzero if a check fails.
