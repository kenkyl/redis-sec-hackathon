from flask import Flask, Blueprint, request, jsonify
from datetime import datetime
import uuid
import redis
import os
# import agent.ticket_agent as ticket_agent

# ticket_agent.setup_agent()
# ticket_agent.check_setup()

# Access environment variables
redis_host = os.getenv("REDIS_HOST")
redis_port = os.getenv("REDIS_PORT")
redis_user = os.getenv("REDIS_USER")
redis_pass = os.getenv("REDIS_PASS")
openai_key = os.getenv("OPENAI_API_KEY")

app = Flask(__name__)
api_bp = Blueprint('api', __name__, url_prefix='/api/v1')

r = redis.Redis(host=redis_host, port=redis_port, username=redis_user, password=redis_pass)
key_prefix = "tickets"
print(f"Redis ping: {r.ping()}")

@api_bp.route("/")
def root():
    return jsonify({
        "message": "Ticket Classifier Agent API",
        "version": "1.0.0",
        "docs": {
            "root": "/api/v1/",
            "create_ticket": "POST /api/v1/tickets",
            "get_ticket": "GET /api/v1/tickets/{ticket_id}",
            "get_queue": "GET /api/v1/tickets/queue"
        }
    })

@api_bp.errorhandler(404)
def not_found(error):
    return jsonify({"error": "Resource not found"}), 404

@api_bp.route("/tickets", methods=['POST'])
def create_ticket():
    data = request.get_json()
    if not data:
        return jsonify({"error": "No JSON data provided"}), 400
    # 1. create ticket entry
    # Generate ticket ID
    ticket_id = f"TCK-{datetime.now().strftime('%Y%m%d')}-{str(uuid.uuid4())[:8]}"
    created_at = datetime.now().isoformat()
    initial_state = {
        "ticket_id": ticket_id,
        "subject": data.get("subject"),
        "description": data.get("description"),
        "customer_email": data.get("customer_email"),
        "customer_id": data.get("customer_id"),
        "status": "processing",
        "created_at": created_at,
        "processing_steps": []
    }

    # Store in Redis
    r.json().set(f"{key_prefix}:{ticket_id}", "$", initial_state)
    
    print(f"Created ticket {ticket_id}")

    #r.xadd("tickets-queue", "*", )

    # Log event to Stream
    r.xadd(
        f"{key_prefix}:events",
        {
            "event": "created",
            "ticket_id": ticket_id,
            "timestamp": datetime.now().isoformat()
        }
    )

    # CALL AGENT / PROCESS TICKET
    # final_state = process_ticket(initial_state)
    
    return jsonify({
        "ticket_id": ticket_id,
        "status": "processing",
        "message": "Ticket received and being processed by AI agent"
    }), 202
    
    # 2. flask calls agent (via method) - TODO
    # Trigger agent processing (sync for demo simplicity)
    # In production: Use Celery or background thread
    # try:
    #     #result = process_ticket(initial_state)
    #     print(f"Agent processed ticket {ticket_id}")
    # except Exception as agent_error:
    #     print(f"Agent processing error for {ticket_id}: {str(agent_error)}")
    #     # Still return success - ticket is created, processing can be retried

    # 3. agent determines action; processes ticket
    # ...
    #return "<p>POST /api/v1/tickets - CREATE TICKET</p>"

@api_bp.route("/tickets/queue", methods=['GET'])
def get_tickets_queue():
    tickets_queue = r.xrange(f"{key_prefix}:events", "-", "+")

    print(tickets_queue)

    decoded_queue = []
    for entry_id, fields in tickets_queue:
        decoded_entry = {
            "id": entry_id.decode() if isinstance(entry_id, bytes) else entry_id,
            "data": {
                k.decode() if isinstance(k, bytes) else k: 
                v.decode() if isinstance(v, bytes) else v 
                for k, v in fields.items()
            }
        }
        decoded_queue.append(decoded_entry)
    
    return jsonify(decoded_queue), 200

@api_bp.route('/tickets/<string:ticket_id>', methods=['GET'])
def get_ticket(ticket_id):
    fetched_ticket = r.json().get(f"{key_prefix}:{ticket_id}")
    print(f"fetched ticket {ticket_id}: {fetched_ticket}")
    return jsonify(fetched_ticket), 200

# register api blueprint
app.register_blueprint(api_bp)