import os
from uuid import UUID

from dotenv import load_dotenv
from flask import Flask, jsonify, request
from postgrest import APIError
from supabase import Client, create_client
from werkzeug.exceptions import HTTPException

load_dotenv()
app = Flask(__name__)
supabase_url = os.environ.get("SUPABASE_URL")
supabase_key = os.environ.get("SUPABASE_PUBLISHABLE_KEY")
if not supabase_url or not supabase_key:
    raise RuntimeError("SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY must be configured")
supabase: Client = create_client(supabase_url, supabase_key)

@app.after_request
def enable_open_cors(response):
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, PATCH, DELETE, OPTIONS"
    return response

def error_response(message, status):
    return jsonify({"error": message}), status

@app.errorhandler(Exception)
def handle_unexpected_error(error):
    if isinstance(error, HTTPException):
        return jsonify({"error": error.description}), error.code or 500
    app.logger.exception("Unexpected API error")
    return jsonify({"error": "Internal API error"}), 500

def valid_uuid(value):
    try: return str(UUID(str(value)))
    except (ValueError, TypeError, AttributeError): return None

def maybe_data(query):
    result = query.maybe_single().execute()
    return result.data if result is not None else None

def require_user(user_id, role=None):
    uid = valid_uuid(user_id)
    if not uid: return None, error_response("user_id must be a valid UUID", 400)
    user = maybe_data(supabase.table("users").select("id,email,role").eq("id", uid))
    if not user: return None, error_response("User not found", 404)
    if role and (user.get("role") or "").lower() != role: return None, error_response("Organizer access required", 403)
    return user, None

@app.get("/")
def index():
    return jsonify({"service":"CampusConnect API","endpoints":["GET /api/events","GET /api/users","POST /api/registrations","DELETE /api/registrations/<event_id>?user_id=<uuid>","GET /api/me/registrations?user_id=<uuid>","GET /api/events/<id>/registrations?organizer_id=<uuid>"]})

@app.get("/api/users")
def list_users():
    try: return jsonify(supabase.table("users").select("id,email,role").order("email").execute().data or []), 200
    except APIError: app.logger.exception("Could not load users"); return error_response("Could not load users",500)

@app.get("/api/events")
def list_events():
    try:
        rows = supabase.table("events").select("*").execute().data or []
        for row in rows:
            result = supabase.table("registrations").select("id", count="exact").eq("event_id", row["id"]).execute()
            row["registrations_count"] = result.count or 0
        return jsonify(rows), 200
    except APIError: app.logger.exception("Could not load events"); return error_response("Could not load events",500)

@app.get("/api/events/<event_id>")
def get_event(event_id):
    event_id=valid_uuid(event_id)
    if not event_id: return error_response("event id must be a valid UUID",400)
    try:
        event=maybe_data(supabase.table("events").select("*").eq("id",event_id))
        return (jsonify(event),200) if event else error_response("Event not found",404)
    except APIError: app.logger.exception("Could not load event"); return error_response("Could not load event",500)

@app.post("/api/events")
def create_event():
    payload=request.get_json(silent=True) or {}
    user,err=require_user(payload.get("organizer_id"),"organizer")
    if err: return err
    title=str(payload.get("title") or "").strip()
    try: capacity=int(payload.get("capacity"))
    except (ValueError,TypeError): return error_response("capacity must be a non-negative integer",400)
    if not title or capacity < 0: return error_response("title and non-negative capacity are required",400)
    try:
        result=supabase.table("events").insert({"organizer_id":user["id"],"title":title,"capacity":capacity,"status":"open"}).execute()
        return jsonify(result.data[0]),201
    except APIError: app.logger.exception("Could not create event"); return error_response("Could not create event",500)

@app.patch("/api/events/<event_id>")
def update_event(event_id):
    event_id=valid_uuid(event_id); payload=request.get_json(silent=True) or {}
    if not event_id: return error_response("event id must be a valid UUID",400)
    user,err=require_user(payload.get("organizer_id"),"organizer")
    if err: return err
    try:
        result=supabase.rpc("update_event_details", {"p_event_id":event_id,"p_organizer_id":user["id"],"p_title":payload.get("title"),"p_capacity":payload.get("capacity")}).execute()
        return jsonify(result.data),200
    except APIError as error:
        message=str(getattr(error,"message",error)); status=409 if "capacity" in message.lower() else (403 if "own" in message.lower() else (404 if "not found" in message.lower() else 400))
        return error_response(message,status)

@app.post("/api/events/<event_id>/close")
def close_event(event_id):
    event_id=valid_uuid(event_id); payload=request.get_json(silent=True) or {}
    if not event_id: return error_response("event id must be a valid UUID",400)
    user,err=require_user(payload.get("organizer_id"),"organizer")
    if err: return err
    try:
        event=maybe_data(supabase.table("events").select("organizer_id").eq("id",event_id))
        if not event: return error_response("Event not found",404)
        if event.get("organizer_id") != user["id"]: return error_response("You do not own this event",403)
        return jsonify(supabase.table("events").update({"status":"closed"}).eq("id",event_id).execute().data[0]),200
    except APIError: app.logger.exception("Could not close event"); return error_response("Could not close event",500)

@app.delete("/api/events/<event_id>")
def delete_event(event_id):
    event_id=valid_uuid(event_id); user_id=request.args.get("organizer_id")
    if not event_id: return error_response("event id must be a valid UUID",400)
    user,err=require_user(user_id,"organizer")
    if err: return err
    try:
        event=maybe_data(supabase.table("events").select("organizer_id").eq("id",event_id))
        if not event: return error_response("Event not found",404)
        if event.get("organizer_id") != user["id"]: return error_response("You do not own this event",403)
        supabase.table("registrations").delete().eq("event_id",event_id).execute()
        supabase.table("events").delete().eq("id",event_id).execute()
        return jsonify({"deleted":True}),200
    except APIError: app.logger.exception("Could not delete event"); return error_response("Could not delete event",500)

@app.post("/api/registrations")
def create_registration():
    payload=request.get_json(silent=True) or {}; user_id=valid_uuid(payload.get("user_id")); event_id=valid_uuid(payload.get("event_id"))
    if not user_id or not event_id: return error_response("user_id and event_id must be valid UUIDs",400)
    try:
        result=supabase.rpc("reserve_event_seat",{"p_user_id":user_id,"p_event_id":event_id}).execute()
        return jsonify(result.data),201
    except APIError as error:
        message=str(getattr(error,"message",error))
        status=409 if any(x in message.lower() for x in ("capacity","already registered","not open")) else (404 if "not found" in message.lower() else 500)
        app.logger.exception("Could not create registration")
        return error_response(message if status != 500 else "Could not create registration",status)

@app.delete("/api/registrations/<event_id>")
def delete_registration(event_id):
    event_id=valid_uuid(event_id); user_id=valid_uuid(request.args.get("user_id"))
    if not event_id or not user_id: return error_response("user_id and event_id must be valid UUIDs",400)
    try:
        supabase.rpc("cancel_event_seat",{"p_user_id":user_id,"p_event_id":event_id}).execute()
        return jsonify({"deleted":True}),200
    except APIError as error:
        message=str(getattr(error,"message",error)); status=404 if "not found" in message.lower() else 500
        app.logger.exception("Could not cancel registration")
        return error_response(message if status == 404 else "Could not cancel registration",status)

@app.get("/api/me/registrations")
def list_user_registrations():
    user_id=valid_uuid(request.args.get("user_id"))
    if not user_id: return error_response("user_id query parameter must be a valid UUID",400)
    try: return jsonify(supabase.table("registrations").select("*").eq("user_id",user_id).execute().data or []),200
    except APIError: app.logger.exception("Could not load user registrations"); return error_response("Could not load registrations",500)

@app.get("/api/events/<event_id>/registrations")
def list_event_registrations(event_id):
    event_id=valid_uuid(event_id); organizer_id=request.args.get("organizer_id")
    if not event_id: return error_response("event id must be a valid UUID",400)
    user,err=require_user(organizer_id,"organizer")
    if err: return err
    try:
        event=maybe_data(supabase.table("events").select("organizer_id").eq("id",event_id))
        if not event: return error_response("Event not found",404)
        if event.get("organizer_id") != user["id"]: return error_response("You do not own this event",403)
        rows=supabase.table("registrations").select("*").eq("event_id",event_id).execute().data or []
        ids=list({row["user_id"] for row in rows if row.get("user_id")})
        users=supabase.table("users").select("id,email,role").in_("id",ids).execute().data if ids else []
        users_by_id={u["id"]:u for u in (users or [])}
        return jsonify([{**row,"user":users_by_id.get(row.get("user_id"))} for row in rows]),200
    except APIError: app.logger.exception("Could not load event registrations"); return error_response("Could not load event registrations",500)

if __name__ == "__main__": app.run(debug=os.environ.get("FLASK_DEBUG","false").lower()=="true")
