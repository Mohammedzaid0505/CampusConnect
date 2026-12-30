# CampusConnect frontend

React + Vite frontend for the existing Flask/Supabase app. The interface uses only the supplied schema fields (event title, organizer, capacity, status; registration identity and timestamp; user email and role).

## Run locally

1. Install Node.js 20 or newer.
2. From this directory run `npm install`.
3. Copy `.env.example` to `.env.local` if you want to change the API URL.
4. Run `npm run dev` and open the URL Vite prints.

When opened on `localhost` or `127.0.0.1`, the frontend uses the local Flask API at `http://127.0.0.1:5001`. On other hosts it defaults to `https://campusconnect-bw9v.onrender.com`. Set `VITE_API_URL` to override either target. It loads real users from `GET /api/users`; select a student or organizer in the top bar to switch profiles.

## Required backend and database rollout

The original API in this repository did not include user listing, event create/edit/close/delete, deregistration, or attendee authorization. The Flask source now includes those endpoints. Redeploy the Render service from this repository before using the full UI.

For atomic seat reservation, deregistration, and capacity edits, run `backend/capacity_functions.sql` once in the Supabase SQL Editor before redeploying the Flask app. It creates three small functions that lock the event row around seat and capacity changes. Registration requests and seat totals then serialize per event, preventing duplicate reservations, overbooking, and capacity reductions below existing registrations.

No direct Supabase key is shipped to the browser. The UI polls the Flask API every 15 seconds and refreshes when the browser tab regains focus.

## Data limitations

The supplied events schema has no event date, description, location, or category columns. The interface therefore leaves dates as “Date to be announced” and does not invent those details. The users schema only provides email and role, so attendee details are shown as email addresses.

Authentication is intentionally not added. Profile switching is a convenience for the current no-auth API and does not prove identity; the API’s role and owner checks prevent accidental cross-role changes but cannot provide real access control without authentication.

## Vercel project settings

Set the Vercel project root to `frontend`. The committed `vercel.json` uses `npm ci`, `npm run build`, and `dist`, with an SPA rewrite to `index.html`. Configure `VITE_API_URL=https://campusconnect-bw9v.onrender.com` for Production, Preview, and Development. This value is a public API base URL, not a secret. The Flask service currently allows the frontend origin with its CORS response headers.
