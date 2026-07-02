import os
import sys
import socket
from supabase import create_client, Client
from supabase_auth.errors import AuthApiError
import config

_client = None

def get_supabase_client():
    global _client
    if _client is not None:
        return _client
    
    url = config.SUPABASE_URL
    key = config.SUPABASE_KEY
    
    if not url or not key:
        print("[VigiLens DB] Warning: SUPABASE_URL or SUPABASE_KEY is not set.")
        return None

    # Automatically sanitize url to remove trailing "/rest/v1/" if present
    url = url.strip()
    if url.endswith("/rest/v1/"):
        url = url[:-9]
    elif url.endswith("/rest/v1"):
        url = url[:-8]
    if url.endswith("/"):
        url = url[:-1]
        
    try:
        _client = create_client(url, key)
        return _client
    except Exception as e:
        print(f"[VigiLens DB] Error initializing Supabase client: {e}")
        return None

def register_user(email, password, name, phone_number, role, department):
    client = get_supabase_client()
    if not client:
        return {"success": False, "error": "Supabase database client not configured."}
        
    try:
        # 1. Sign up the user in Supabase Auth
        response = client.auth.sign_up(credentials={
            "email": email,
            "password": password
        })
        
        user = response.user
        if not user:
            return {"success": False, "error": "Registration failed — no user returned."}
            
        # 2. Store extra profile details in the 'profiles' table
        profile_data = {
            "id": user.id,
            "name": name,
            "phone_number": phone_number,
            "role": role,
            "department": department
        }
        
        client.table("profiles").insert(profile_data).execute()
        return {"success": True, "user_id": user.id}
        
    except AuthApiError as e:
        return {"success": False, "error": e.message}
    except Exception as e:
        return {"success": False, "error": f"Database insertion error: {str(e)}"}

def login_user(email, password, ip, user_agent, hostname):
    client = get_supabase_client()
    if not client:
        return {"success": False, "error": "Supabase database client not configured."}
        
    try:
        # 1. Sign in with password
        response = client.auth.sign_in_with_password(credentials={
            "email": email,
            "password": password
        })
        
        user = response.user
        if not user:
            return {"success": False, "error": "Login failed — credentials invalid."}
            
        # 2. Fetch profile details
        profile_res = client.table("profiles").select("*").eq("id", user.id).execute()
        profile_data = profile_res.data[0] if (profile_res and profile_res.data) else {}
        
        name = profile_data.get("name", "Unknown User")
        role = profile_data.get("role", "Security Officer")
        
        # 3. Log the login event
        log_entry = {
            "user_id": user.id,
            "email": email,
            "name": name,
            "ip_address": ip,
            "user_agent": user_agent,
            "device_name": hostname
        }
        client.table("login_logs").insert(log_entry).execute()
        
        return {
            "success": True,
            "user": {
                "id": user.id,
                "email": email,
                "name": name,
                "role": role,
                "department": profile_data.get("department", "")
            }
        }
        
    except AuthApiError as e:
        return {"success": False, "error": e.message}
    except Exception as e:
        return {"success": False, "error": f"Database error during login: {str(e)}"}

def log_alert_db(bag_id, object_type, source, threat_level):
    client = get_supabase_client()
    if not client:
        return
        
    try:
        alert_data = {
            "bag_id": str(bag_id),
            "object_type": object_type,
            "source": source,
            "threat_level": threat_level,
            "status": "Alert",
            "is_false_alarm": False
        }
        client.table("alerts").insert(alert_data).execute()
    except Exception as e:
        print(f"[VigiLens DB] Error logging alert to Supabase: {e}")

def update_alert_status_db(bag_id, status, is_false_alarm, resolved_by_uuid=None):
    client = get_supabase_client()
    if not client:
        return {"success": False, "error": "Supabase client not initialized."}
        
    try:
        import datetime
        update_data = {
            "status": status,
            "is_false_alarm": is_false_alarm,
            "resolved_at": datetime.datetime.now(datetime.timezone.utc).isoformat()
        }
        if resolved_by_uuid:
            update_data["resolved_by"] = resolved_by_uuid
            
        # Execute query: update alerts set status = ?, is_false_alarm = ? where bag_id = ?
        client.table("alerts").update(update_data).eq("bag_id", str(bag_id)).execute()
        return {"success": True}
    except Exception as e:
        print(f"[VigiLens DB] Error updating alert status: {e}")
        return {"success": False, "error": str(e)}

def fetch_alerts_db():
    client = get_supabase_client()
    if not client:
        return []
        
    try:
        res = client.table("alerts").select("*").order("created_at", desc=True).limit(100).execute()
        return res.data if (res and res.data) else []
    except Exception as e:
        print(f"[VigiLens DB] Error fetching alert history: {e}")
        return []
