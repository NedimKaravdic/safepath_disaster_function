

import requests
import json
import os
from typing import Dict, List, Tuple, Any
from datetime import datetime, timezone
import functions_framework


GDACS_API_URL = "********"
SUPABASE_API_URL = "********"
SUPABASE_API_KEY = "********"

GDACS_API_URL = "********"
SUPABASE_API_URL = "********"
SUPABASE_API_KEY = "********"

ELEVENLABS_API_KEY = os.environ.get('ELEVENLABS_API_KEY', '********')
ELEVENLABS_AGENT_ID = os.environ.get('ELEVENLABS_AGENT_ID', '********')
ELEVENLABS_PHONE_NUMBER_ID = os.environ.get('ELEVENLABS_PHONE_NUMBER_ID', '********')  


PHONE_CALLS_ENABLED = bool(
    ELEVENLABS_API_KEY and 
    ELEVENLABS_AGENT_ID and 
    ELEVENLABS_PHONE_NUMBER_ID and
    ELEVENLABS_API_KEY != 'YOUR_API_KEY_HERE'
)

PHONE_CALLS_ENABLED = bool(ELEVENLABS_API_KEY and ELEVENLABS_AGENT_ID)


DISASTER_CONFIG = {
    "TC": {"name": "Tropical Cyclone", "base_radius": 200, "max_radius": 350},
    "EQ": {"name": "Earthquake", "base_radius": 100, "max_radius": 200},
    "FL": {"name": "Flood", "base_radius": 50, "max_radius": 150},
    "DR": {"name": "Drought", "base_radius": 150, "max_radius": 300},
    "VO": {"name": "Volcano", "base_radius": 75, "max_radius": 150},
    "WF": {"name": "Wildfire", "base_radius": 50, "max_radius": 100},
    "TS": {"name": "Tsunami", "base_radius": 100, "max_radius": 250},
}

SEVERITY_MULTIPLIERS = {
    "Red": 1.5,
    "Orange": 1.2,
    "Green": 1.0,
}


def load_state_from_supabase() -> Dict[str, Any]:

    try:
        response = requests.get(
            f"{SUPABASE_API_URL}/disaster-state",
            headers={"x-api-key": SUPABASE_API_KEY},
            timeout=10
        )
        
        if response.status_code == 200:
            data = response.json()
            if data.get("success") and data.get("data"):
                state_data = data["data"]
                processed = {
                    tuple(item) for item in state_data.get("processed_disasters", [])
                }
                print(f"✅ Loaded {len(processed)} disasters from Supabase")
                return {
                    "processed_disasters": processed,
                    "last_updated": state_data.get("last_updated")
                }
        
        print("ℹ️ No previous state found, starting fresh")
        return {"processed_disasters": set(), "last_updated": None}
        
    except Exception as e:
        print(f"⚠️ Error loading state: {e}")
        return {"processed_disasters": set(), "last_updated": None}


def save_state_to_supabase(processed_disasters: set) -> bool:

    try:
        payload = {
            "processed_disasters": [list(item) for item in processed_disasters],
            "last_updated": datetime.now(timezone.utc).isoformat()
        }
        
        response = requests.post(
            f"{SUPABASE_API_URL}/disaster-state",
            headers={
                "x-api-key": SUPABASE_API_KEY,
                "Content-Type": "application/json"
            },
            json=payload,
            timeout=10
        )
        
        if response.status_code in [200, 201]: 
            print(f"💾 State saved to Supabase ({len(processed_disasters)} disasters)")
            return True
        else:
            print(f"⚠️ Failed to save state: {response.status_code}")
            return False
            
    except Exception as e:
        print(f"⚠️ Error saving state: {e}")
        return False


def determine_radius(disaster_type: str, severity: str, magnitude: float = None) -> int:
 
    config = DISASTER_CONFIG.get(disaster_type, {"base_radius": 100, "max_radius": 200})
    base_radius = config["base_radius"]
    max_radius = config["max_radius"]

    severity_mult = SEVERITY_MULTIPLIERS.get(severity, 1.0)
    radius = base_radius * severity_mult
    

    if disaster_type == "EQ" and magnitude:
        if magnitude >= 7.0:
            radius *= 1.5
        elif magnitude >= 6.0:
            radius *= 1.3
        elif magnitude >= 5.0:
            radius *= 1.1
    
   
    elif disaster_type == "TC" and magnitude:
        if magnitude >= 130:  
            radius *= 1.4
        elif magnitude >= 100: 
            radius *= 1.2
    
   
    radius = min(radius, max_radius)
    
    return int(radius)


def fetch_disasters() -> List[Dict]:

    try:
        response = requests.get(GDACS_API_URL, timeout=15)
        response.raise_for_status()
        data = response.json()
        
        features = data.get("features", [])
        print(f"📦 Fetched {len(features)} disaster events from GDACS")
        return features
        
    except Exception as e:
        print(f"❌ Error fetching disasters: {e}")
        return []


def notify_users_via_supabase(disaster: Dict, radius_km: int) -> Dict[str, Any]:
  
    try:
        properties = disaster.get("properties", {})
        geometry = disaster.get("geometry", {})
        coordinates = geometry.get("coordinates", [0, 0])
        
       
        disaster_info = {
            "event_id": properties.get("eventid"),
            "episode_id": properties.get("episodeid"),
            "type": properties.get("eventtype"),
            "name": properties.get("name", "Unknown"),
            "severity": properties.get("alertlevel", "Green"),
            "description": properties.get("description", ""),
            "url": properties.get("url", ""),
            "from_date": properties.get("fromdate"),
            "to_date": properties.get("todate"),
            "lat": coordinates[1], 
            "lon": coordinates[0]   
        }
        
     
        payload = {
            "lat": coordinates[1],
            "lon": coordinates[0],
            "radius_km": radius_km,
            "disaster_info": disaster_info,
            "include_phone_numbers": True  
        }
        
        response = requests.post(
            f"{SUPABASE_API_URL}/users/nearby",
            headers={
                "x-api-key": SUPABASE_API_KEY,
                "Content-Type": "application/json"
            },
            json=payload,
            timeout=15
        )
        
        if response.status_code == 200:
            result = response.json()
            print(f"🔍 DEBUG - Supabase response: {json.dumps(result, indent=2)}")
            
            users_notified = result.get("count", 0)
            users_data = result.get("data", [])  
            
       
            users_with_phones = []
            for user in users_data:
                phone_country_code = user.get("phone_country_code", "")
                phone_number = user.get("phone_number", "")
                if phone_country_code and phone_number:
                    full_phone = f"{phone_country_code}{phone_number}"
                    users_with_phones.append({
                        "user_id": user.get("id"),
                        "phone_number": phone_number,
                        "full_name": user.get("full_name", "Unknown"),
                        "location_lat": user.get("location_lat"),
                        "location_lon": user.get("location_lon"),
                        "location_address": user.get("location_address"),
                        "mobility_constraints": user.get("mobility_constraints"),
                        "language_preference": user.get("language_preference", "en"),
                        "distance_km": user.get("distance_km")
                    })
            
            print(f"✅ Found {users_notified} users, {len(users_with_phones)} with phone numbers")
            
     
            if users_with_phones:
                for user in users_with_phones:
                    print(f"   📱 {user.get('full_name')} ({user.get('user_id')}): {user.get('phone_number')}")
            else:
                print(f"   ⚠️  No users with valid phone numbers")
   
            call_results = []  
            if users_with_phones and PHONE_CALLS_ENABLED:
                print(f"📞 Phone calls ENABLED - initiating {len(users_with_phones)} calls")
                call_results = initiate_disaster_calls(users_with_phones, disaster_info)
            elif users_with_phones and not PHONE_CALLS_ENABLED:
                print(f"⚠️  Phone calls DISABLED - {len(users_with_phones)} users have phone numbers but ElevenLabs not configured")
            
            return {
                "users_notified": users_notified,
                "calls_initiated": len(call_results),
                "call_results": call_results,
                "phone_calls_enabled": PHONE_CALLS_ENABLED
            }
        else:
            print(f"⚠️ Notification failed: {response.status_code} - {response.text}")
            return {
                "users_notified": 0,
                "calls_initiated": 0,
                "call_results": []
            }
            
    except Exception as e:
        print(f"❌ Error notifying users: {e}")
        return {
            "users_notified": 0,
            "calls_initiated": 0,
            "call_results": [],
            "error": str(e)
        }


def initiate_disaster_calls(users: List[Dict], disaster_info: Dict) -> List[Dict]:
 
    call_results = []
    
    if not ELEVENLABS_API_KEY or not ELEVENLABS_AGENT_ID or not ELEVENLABS_PHONE_NUMBER_ID:
        print(f"⚠️  ElevenLabs not configured. Set ELEVENLABS_API_KEY, ELEVENLABS_AGENT_ID, and ELEVENLABS_PHONE_NUMBER_ID")
        for user in users:
            call_results.append({
                "user_id": user.get("user_id"),
                "phone_number": user.get("phone_number"),
                "status": "not_configured",
                "message": "ElevenLabs credentials not set"
            })
        return call_results
    
 
    valid_users = [u for u in users if u.get("phone_number")]
    if not valid_users:
        print("⚠️ No users with valid phone numbers")
        return call_results
    
 
    recipients = []
    for user in valid_users:

        user_name = user.get("full_name", "User")
        user_lat = user.get('location_lat')
        user_lon = user.get('location_lon')
        user_language = user.get("language_preference", "en")  
        
        if user.get("location_address"):
            user_location = user.get("location_address")
        elif user_lat and user_lon:
            user_location = f"GPS coordinates: Latitude {user_lat}, Longitude {user_lon}"
        else:
            user_location = "Location unknown"

        disaster_type_names = {
            "TC": "Tropical Cyclone",
            "EQ": "Earthquake", 
            "FL": "Flood",
            "DR": "Drought",
            "VO": "Volcanic Eruption",
            "WF": "Wildfire",
            "TS": "Tsunami"
        }
        disaster_type = disaster_type_names.get(disaster_info.get("type"), disaster_info.get("type", "disaster"))
        disaster_name = disaster_info.get("name", "Unknown Disaster")
        disaster_severity = disaster_info.get("severity", "Unknown")
        disaster_lat = disaster_info.get('lat')
        disaster_lon = disaster_info.get('lon')
        
        disaster_distance_km = user.get("distance_km", "unknown")
   
        if disaster_lat and disaster_lon:
            disaster_location = f"Latitude {disaster_lat}, Longitude {disaster_lon}"
        else:
            disaster_location = disaster_info.get("name", "your area")
        

        mobility_constraints = user.get("mobility_constraints", {})
        if isinstance(mobility_constraints, dict):
            constraints_list = mobility_constraints.get("constraints", [])
            disability_info = ", ".join(constraints_list) if constraints_list else "No special mobility constraints"
        else:
            disability_info = "No special mobility constraints"
        

        phone_number = user.get("phone_number", "").replace(" ", "").replace("-", "").replace("(", "").replace(")", "")
        

        recipient = {
            "id": user.get("user_id"),
            "phone_number": phone_number,
            "conversation_initiation_client_data": {
                "dynamic_variables": {
 
                    "name": user_name,
                    "person_location": user_location,
                    "latitude": str(user_lat) if user_lat else "unknown",
                    "longitude": str(user_lon) if user_lon else "unknown",
                    "disability_info": disability_info,
                    "language": user_language,
                    
              
                    "disaster_type": disaster_type,
                    "disaster_name": disaster_type,
                    "disaster_location": disaster_location,
                    "disaster_latitude": str(disaster_lat) if disaster_lat else "unknown",
                    "disaster_longitude": str(disaster_lon) if disaster_lon else "unknown",
                    "disaster_severity": disaster_severity,
                    "disaster_distance_km": str(disaster_distance_km)
                }
            }
        }
        recipients.append(recipient)
    

    if recipients:
        print(f"🔍 DEBUG - Dynamic variables for first recipient:")
        print(json.dumps(recipients[0]["conversation_initiation_client_data"]["dynamic_variables"], indent=2))
    
    try:
        print(f"📞 Initiating batch call for {len(recipients)} recipients...")
        

        response = requests.post(
            "https://api.elevenlabs.io/v1/convai/batch-calling/submit",
            headers={
                "xi-api-key": ELEVENLABS_API_KEY,
                "Content-Type": "application/json"
            },
            json={
                "call_name": f"Disaster Alert - {disaster_info.get('name', 'Unknown')}",
                "agent_id": ELEVENLABS_AGENT_ID,
                "agent_phone_number_id": ELEVENLABS_PHONE_NUMBER_ID,  # Twilio phone number ID
                "recipients": recipients
            },
            timeout=30
        )
        
        if response.status_code in [200, 201]:
            result = response.json()
            batch_id = result.get("id", "unknown")
            status = result.get("status", "unknown")
            total_scheduled = result.get("total_calls_scheduled", 0)
            
            print(f"✅ Batch call created: {batch_id}")
            print(f"   Status: {status}")
            print(f"   Total calls scheduled: {total_scheduled}")
  
            for user in valid_users:
                call_results.append({
                    "user_id": user.get("user_id"),
                    "phone_number": user.get("phone_number"),
                    "full_name": user.get("full_name", "User"),
                    "status": "scheduled",
                    "batch_id": batch_id,
                    "message": "Call scheduled successfully"
                })
        else:
            error_msg = response.text
            print(f"❌ Batch call failed: {response.status_code} - {error_msg}")
            

            for user in valid_users:
                call_results.append({
                    "user_id": user.get("user_id"),
                    "phone_number": user.get("phone_number"),
                    "full_name": user.get("full_name", "User"),
                    "status": "failed",
                    "error": f"HTTP {response.status_code}: {error_msg}"
                })
                
    except Exception as e:
        print(f"❌ Error creating batch call: {e}")

        for user in valid_users:
            call_results.append({
                "user_id": user.get("user_id"),
                "phone_number": user.get("phone_number"),
                "full_name": user.get("full_name", "User"),
                "status": "error",
                "error": str(e)
            })
    
    return call_results


def process_disasters(state: Dict[str, Any]) -> Dict[str, Any]:

    processed_disasters = state["processed_disasters"]
    disasters = fetch_disasters()
    
    new_disasters = []
    skipped_count = 0
    notified_count = 0
    
    for disaster in disasters:
        properties = disaster.get("properties", {})
        event_id = properties.get("eventid")
        episode_id = properties.get("episodeid")
        
        if not event_id or not episode_id:
            continue
        
        disaster_key = (event_id, episode_id)
        

        if disaster_key in processed_disasters:
            skipped_count += 1
            continue
        
        disaster_type = properties.get("eventtype", "")
        severity = properties.get("alertlevel", "Green")
        magnitude = properties.get("severity", {}).get("value")
        
   
        radius = determine_radius(disaster_type, severity, magnitude)
        
  
        geometry = disaster.get("geometry", {})
        coordinates = geometry.get("coordinates", [0, 0])
        lat, lon = coordinates[1], coordinates[0]  
        print(f"🚨 NEW DISASTER: {properties.get('name')} ({disaster_type}/{severity}) - {radius}km radius")
        print(f"   📍 Location: Lat {lat:.4f}, Lon {lon:.4f}")
        

        notification_result = notify_users_via_supabase(disaster, radius)
        users_notified = notification_result.get("users_notified", 0)
        calls_initiated = notification_result.get("calls_initiated", 0)
        notified_count += users_notified
        

        processed_disasters.add(disaster_key)
        new_disasters.append({
            "event_id": event_id,
            "episode_id": episode_id,
            "name": properties.get("name"),
            "type": disaster_type,
            "severity": severity,
            "radius": radius,
            "users_notified": users_notified,
            "calls_initiated": calls_initiated,
            "call_results": notification_result.get("call_results", [])
        })
    

    save_state_to_supabase(processed_disasters)
    
    return {
        "total_disasters": len(disasters),
        "new_disasters": len(new_disasters),
        "skipped_duplicates": skipped_count,
        "users_notified": notified_count,
        "new_disaster_details": new_disasters,
        "processed_count": len(processed_disasters)
    }


@functions_framework.http
def check_disasters(request):

    print("🔍 Starting disaster check...")
    print(f"⏰ Triggered at: {datetime.now(timezone.utc).isoformat()}")
    
    try:
        # Load state
        state = load_state_from_supabase()
        
        # Process disasters
        results = process_disasters(state)
        
        # Log summary
        print(f"\n📊 SUMMARY:")
        print(f"   Total disasters: {results['total_disasters']}")
        print(f"   New disasters: {results['new_disasters']}")
        print(f"   Skipped duplicates: {results['skipped_duplicates']}")
        print(f"   Users notified: {results['users_notified']}")
        print(f"   Total processed: {results['processed_count']}")
        
        return {
            "success": True,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "results": results
        }, 200
        
    except Exception as e:
        print(f"❌ Fatal error: {e}")
        return {
            "success": False,
            "error": str(e),
            "timestamp": datetime.now(timezone.utc).isoformat()
        }, 500


# For local testing
if __name__ == "__main__":
    print("🧪 Running local test...")
    
    class MockRequest:
        pass
    
    result, status = check_disasters(MockRequest())
    print(f"\n✅ Test complete: {status}")
    print(json.dumps(result, indent=2))
