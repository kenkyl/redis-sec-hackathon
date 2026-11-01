from flask import Flask, Blueprint, request, jsonify
from datetime import datetime, timezone
import uuid
import redis
import os
from openai import OpenAI
from redis.commands.search.query import Query

# Access environment variables
redis_host = os.getenv("REDIS_HOST")
redis_port = os.getenv("REDIS_PORT")
redis_user = os.getenv("REDIS_USER")
redis_pass = os.getenv("REDIS_PASS")
openai_key = os.getenv("OPENAI_API_KEY")

# create redis client
r = redis.Redis(
    host=redis_host, 
    port=redis_port, 
    username=redis_user, 
    password=redis_pass,
    decode_responses=True
)
key_prefix = "tickets"
index_name = f"{key_prefix}_idx"

try:
    print(f"Redis ping: {r.ping()}")
except:
    print("error connecting to Redis")

openai_client = OpenAI(api_key=openai_key)

# create flask app
app = Flask(__name__)
api_bp = Blueprint('api', __name__, url_prefix='/api/v1')

def create_ticket_index():
    """
    Create a Redis Search index on ticket documents.
    
    This allows fast searching by customer_id, status, etc.
    """

    # Check if index already exists
    try:
        r.ft(index_name).info()
        print(f"✓ Index '{index_name}' already exists")
        return True
    except redis.ResponseError:
        print(f"Creating index '{index_name}'...")
    
    try:
        # Create index using FT.CREATE command
        r.execute_command(
            "FT.CREATE", index_name,
            "ON", "JSON",                           # Index JSON documents
            "PREFIX", "1", "tickets:",              # Index keys starting with "tickets:"
            "SCHEMA",
                "$.ticket_id", "AS", "ticket_id", "TAG",          # Searchable as tag
                "$.customer_id", "AS", "customer_id", "TAG",      # Searchable as tag
                "$.customer_email", "AS", "customer_email", "TAG",
                "$.status", "AS", "status", "TAG",                # Filter by status
                "$.subject", "AS", "subject", "TEXT",             # Full-text search
                "$.description", "AS", "description", "TEXT",     # Full-text search
                "$.created_at", "AS", "created_at", "NUMERIC", "SORTABLE"  # Sortable by date
        )
        
        print(f"✓ Index '{index_name}' created successfully")
        print("\nIndex schema:")
        print("  - ticket_id (TAG)")
        print("  - customer_id (TAG) ← Used for customer search")
        print("  - customer_email (TAG)")
        print("  - status (TAG)")
        print("  - subject (TEXT)")
        print("  - description (TEXT)")
        print("  - created_at (NUMERIC, SORTABLE)")
        return True
        
    except Exception as e:
        print(f"✗ Error creating index: {e}")
        return False

# create Redis index
create_ticket_index()

# index/root
@api_bp.route("/")
def root():
    return jsonify({
        "message": "Ticket Classifier Agent API v0.1",
        "version": "1.0.0",
        "docs": {
            "root": "/api/v1/",
            "create_ticket": "POST /api/v1/tickets",
            "get_ticket": "GET /api/v1/tickets/{ticket_id}",
            "get_queue": "GET /api/v1/tickets/queue"
        }
    })

# POST - new ticket
@api_bp.route("/tickets", methods=['POST'])
def create_ticket():
    data = request.get_json()
    if not data:
        return jsonify({"error": "No JSON data provided"}), 400
    # 1. create ticket entry
    # Generate ticket ID
    created_at = datetime.now(timezone.utc).timestamp()
    ticket_id = f"TCK-{created_at}"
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
            "timestamp": created_at
        }
    )
    # TODO - listen on stream; capture new tickets; create vector embeddings and update keys

    # CALL AGENT / PROCESS TICKET - TODO
    # final_state = process_ticket(initial_state)
    
    return jsonify({
        "ticket_id": ticket_id,
        "status": "processing",
        "message": "Ticket received and being processed by AI agent"
    }), 202
    
# GET - tickets queue (stream)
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

# GET - ticket by id
@api_bp.route('/tickets/<string:ticket_id>', methods=['GET'])
def get_ticket(ticket_id):
    fetched_ticket = r.json().get(f"{key_prefix}:{ticket_id}")
    print(f"fetched ticket {ticket_id}: {fetched_ticket}")
    return jsonify(fetched_ticket), 200

# GET - ai ticket summary
@api_bp.route('/tickets/summary/<string:customer_id>', methods=['GET'])
def summarize_customer_tickets(customer_id):
    """
    Summarize all tickets for a specific customer using OpenAI.
    Simple version - no query params, just a straightforward summary.
    """
    try:
        # Find all tickets for this customer
        # query = Query(f"@customer_id:{{{customer_id}}}").sort_by("created_at", asc=False)
        # results = r.ft("tickets_idx").search(query)

        results = r.ft(index_name=index_name).search(
            Query(f"@customer_id:{{{customer_id}}}").sort_by("created_at", asc=False)
        )

        print(results)

        tickets_search = []
        
        for doc in results.docs:
            ticket = r.json().get(doc.id)
            if ticket:
                tickets_search.append(ticket)
        
        # Check if customer has any tickets
        if not tickets_search:
            return jsonify({
                "customer_id": customer_id,
                "ticket_count": 0,
                "summary": "No tickets found for this customer."
            }), 200
        
        
        # Build context for OpenAI
        tickets_context = ""
        for i, ticket in enumerate(customer_tickets, 1):
            tickets_context += f"""
                Ticket {i}:
                - Subject: {ticket.get('subject')}
                - Description: {ticket.get('description')}
                - Status: {ticket.get('status')}
                - Created: {ticket.get('created_at')}
            """
        # Create summarization prompt
        prompt = f"""Summarize these {len(customer_tickets)} support tickets from customer {customer_id}:
            {tickets_context}

            Provide a concise summary (3-4 sentences) that covers:
            - Main issues they're experiencing
            - Overall severity level
            - Any patterns or concerns
        """
        
        # Call OpenAI
        print(f"Generating summary for customer {customer_id} ({len(customer_tickets)} tickets)")
        
        response = openai_client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {
                    "role": "system", 
                    "content": "You are a customer support analyst. Summarize ticket histories clearly and concisely."
                },
                {
                    "role": "user", 
                    "content": prompt
                }
            ],
            temperature=0.3
        )
        
        print(response)
        summary = response.choices[0].message.content
        
        # Return result
        return jsonify({
            "customer_id": customer_id,
            "ticket_count": len(customer_tickets),
            "summary": summary,
            "generated_at": datetime.now().isoformat()
        }), 200
        
    except Exception as e:
        print(f"Error generating summary: {e}")
        return jsonify({"error": f"Failed to generate summary: {str(e)}"}), 500


# error handler
@api_bp.errorhandler(404)
def not_found(error):
    return jsonify({"error": "Resource not found"}), 404

# register api blueprint
app.register_blueprint(api_bp)