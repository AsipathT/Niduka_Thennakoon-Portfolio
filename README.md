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

The contact implementation uses the Resend Python SDK. It reads the environment variables listed below.

### Required environment variable names

- `SECRET_KEY`
- `RESEND_API_KEY`
- `MAIL_SENDER`
- `MAIL_RECIPIENT`
- `TRUST_PROXY`

Keep `FLASK_DEBUG` unset in production. Render's manifest sets `TRUST_PROXY=true`.

## Production self-check

After installing requirements, run:

```powershell
python check_prod.py
```

The self-check starts the Flask WSGI app with debug mode disabled, checks production routes and response content, and exits nonzero if a check fails.

## Static build

Generate and verify the static-host output with:

```powershell
python check_build.py
```

The verified output is written to `build/`, including project directory indexes, `404.html`, `robots.txt`, and `sitemap.xml`.
