# CampusConnect API

Flask API for CampusConnect events and registrations. Data is stored in Supabase.

## Local setup

Use Python 3.11 or newer. From the repository root:

```powershell
py -3 -m venv backend/.venv
backend/.venv/Scripts/python -m pip install -r backend/requirements.txt
Copy-Item backend/.env.example backend/.env
```

Set `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY` in `backend/.env`, then run:

```powershell
backend/.venv/Scripts/python -m flask --app backend/app.py run
```

The API index is at `http://127.0.0.1:5000/`.

## Deploy to Render

Push this repository to GitHub, then create a Render Blueprint from the repository and select the included `render.yaml`. In Render, provide `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY` for the web service. These values are intentionally not stored in the repository. Render builds with the backend requirements and starts the app using Gunicorn on Render's assigned port.

## API routes

- `GET /` — service information and route list
- `GET /api/events`
- `GET /api/events/<id>`
- `POST /api/registrations`
- `GET /api/me/registrations?user_id=<uuid>`
- `GET /api/events/<id>/registrations`

The current API does not implement authentication. Configure Supabase Row Level Security and policies to match this access model before using real user data.


## Frontend

The React application lives in [frontend/README.md](frontend/README.md). It uses the Flask API at the configured Render URL. Deploy the updated backend and run the one-time SQL functions in `backend/capacity_functions.sql` before enabling registration mutations.
