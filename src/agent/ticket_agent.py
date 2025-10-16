"""
Redis-based memory and index setup for ticket classifier agent.
"""
import redis
import os
from datetime import datetime
from enum import Enum
from typing import List, Optional
from pydantic import BaseModel, Field

# Access environment variables
redis_host = os.getenv("REDIS_HOST", "localhost")
redis_port = int(os.getenv("REDIS_PORT", 6379))
redis_user = os.getenv("REDIS_USER", "default")
redis_pass = os.getenv("REDIS_PASS", "")
openai_key = os.getenv("OPENAI_API_KEY")

# Create Redis client with decode_responses for easier JSON handling
r = redis.Redis(
    host=redis_host,
    port=redis_port,
    username=redis_user if redis_user != "default" else None,
    password=redis_pass if redis_pass else None,
    decode_responses=True 
)

key_prefix = "tickets"
print(f"Redis ping: {r.ping()}")


# ============================================================================
# Ticket-Specific Enums and Models
# ============================================================================

class TicketCategory(str, Enum):
    """Ticket categories for classification."""
    TECHNICAL = "technical"
    BILLING = "billing"
    FEATURE_REQUEST = "feature_request"
    BUG = "bug"
    GENERAL = "general"


class TicketSeverity(str, Enum):
    """Ticket severity levels."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class TicketSentiment(str, Enum):
    """Customer sentiment analysis."""
    POSITIVE = "positive"
    NEUTRAL = "neutral"
    NEGATIVE = "negative"
    ANGRY = "angry"


class TicketStatus(str, Enum):
    """Ticket processing status."""
    NEW = "new"
    PROCESSING = "processing"
    COMPLETED = "completed"
    ERROR = "error"


# ============================================================================
# Ticket Index Setup
# ============================================================================

def create_ticket_index():
    """
    Create Redis Search index for tickets.
    
    This allows for:
    - Full-text search on subject/description
    - Tag-based filtering (category, severity, status)
    - Vector similarity search for finding similar tickets
    """
    
    # Check if index already exists
    try:
        r.ft("tickets_idx").info()
        print("✓ Tickets index already exists")
        return True
    except redis.ResponseError:
        print("Creating tickets index...")
    
    # Create index using raw Redis commands (simpler than redisvl for hackathon)
    try:
        # FT.CREATE command
        index_def = [
            "tickets_idx",
            "ON", "JSON",
            "PREFIX", "1", "tickets:",
            "SCHEMA",
                "$.ticket_id", "AS", "ticket_id", "TAG",
                "$.subject", "AS", "subject", "TEXT", "WEIGHT", "2.0",
                "$.description", "AS", "description", "TEXT",
                "$.category", "AS", "category", "TAG",
                "$.severity", "AS", "severity", "TAG",
                "$.status", "AS", "status", "TAG",
                "$.sentiment", "AS", "sentiment", "TAG",
                "$.assigned_team", "AS", "assigned_team", "TAG",
                "$.priority_score", "AS", "priority_score", "NUMERIC", "SORTABLE",
                "$.created_at", "AS", "created_at", "TEXT",
                "$.embedding", "AS", "embedding", "VECTOR", "FLAT", "6",
                    "TYPE", "FLOAT32",
                    "DIM", "1536",
                    "DISTANCE_METRIC", "COSINE"
        ]
        
        r.execute_command("FT.CREATE", *index_def)
        print("✓ Tickets index created successfully")
        return True
        
    except Exception as e:
        print(f"✗ Error creating index: {e}")
        return False


def create_team_agents():
    """
    Initialize team/agent availability tracking.
    
    Uses Redis Hashes to track which agents are available.
    """
    teams = {
        "engineering": ["alice", "bob", "charlie"],
        "billing": ["david", "emma"],
        "support": ["frank", "grace"],
        "product": ["henry"]
    }
    
    for team, agents in teams.items():
        key = f"team:{team}:agents"
        # Set all agents as available by default
        agent_status = {agent: "available" for agent in agents}
        r.hset(key, mapping=agent_status)
        print(f"✓ Initialized {team} team with {len(agents)} agents")


def create_sample_customers():
    """
    Create sample customer data for testing premium routing.
    """
    customers = [
        {
            "customer_id": "CUST-001",
            "name": "Acme Corp",
            "tier": "premium",
            "email": "contact@acme.com"
        },
        {
            "customer_id": "CUST-002",
            "name": "Basic Inc",
            "tier": "standard",
            "email": "support@basic.com"
        }
    ]
    
    for customer in customers:
        r.json().set(
            f"customer:{customer['customer_id']}", 
            "$", 
            customer
        )
    print(f"✓ Created {len(customers)} sample customers")


# ============================================================================
# Main Setup Function
# ============================================================================

def setup_agent():
    """
    Initialize all Redis structures for the ticket classifier agent.
    
    This creates:
    1. Search index for tickets
    2. Team/agent availability
    3. Sample customer data
    """
    print("\n" + "="*60)
    print("Setting up Ticket Classifier Agent")
    print("="*60 + "\n")
    
    try:
        # Test Redis connection
        if not r.ping():
            raise Exception("Cannot connect to Redis")
        print("✓ Redis connection successful\n")
        
        # Create ticket search index
        create_ticket_index()
        print()
        
        # Initialize teams
        create_team_agents()
        print()
        
        # Create sample customers
        create_sample_customers()
        print()
        
        print("="*60)
        print("✓ Agent setup complete!")
        print("="*60 + "\n")
        
        return True
        
    except Exception as e:
        print(f"\n✗ Setup failed: {e}\n")
        return False


# ============================================================================
# Helper Functions for Testing
# ============================================================================

def check_setup():
    """
    Verify that all Redis structures are in place.
    """
    print("\nChecking setup...\n")
    
    checks = {
        "Redis connection": False,
        "Tickets index": False,
        "Engineering team": False,
        "Sample customers": False
    }
    
    try:
        # Check Redis
        r.ping()
        checks["Redis connection"] = True
        
        # Check index
        r.ft("tickets_idx").info()
        checks["Tickets index"] = True
        
        # Check teams
        if r.exists("team:engineering:agents"):
            checks["Engineering team"] = True
        
        # Check customers
        if r.exists("customer:CUST-001"):
            checks["Sample customers"] = True
        
    except Exception as e:
        print(f"Check error: {e}")
    
    # Print results
    for check, status in checks.items():
        symbol = "✓" if status else "✗"
        print(f"{symbol} {check}")
    
    all_good = all(checks.values())
    print(f"\n{'✓ All checks passed!' if all_good else '✗ Some checks failed'}\n")
    return all_good


def reset_agent():
    """
    DANGER: Delete all agent data from Redis.
    Use this to start fresh.
    """
    print("\nWARNING: This will delete all ticket data!")
    confirm = input("Type 'yes' to confirm: ")
    
    if confirm.lower() != 'yes':
        print("Reset cancelled")
        return
    
    try:
        # Drop index
        try:
            r.ft("tickets_idx").dropindex(delete_documents=True)
            print("✓ Dropped tickets index")
        except:
            pass
        
        # Delete all ticket keys
        for key in r.scan_iter("ticket:*"):
            r.delete(key)
        print("✓ Deleted ticket data")
        
        # Delete team keys
        for key in r.scan_iter("team:*"):
            r.delete(key)
        print("✓ Deleted team data")
        
        # Delete customer keys
        for key in r.scan_iter("customer:*"):
            r.delete(key)
        print("✓ Deleted customer data")
        
        # Delete queue
        r.delete("ticket_queue")
        print("✓ Deleted priority queue")
        
        # Delete streams
        r.delete("ticket_events")
        print("✓ Deleted event stream")
        
        print("\n✓ Reset complete\n")
        
    except Exception as e:
        print(f"\n✗ Reset error: {e}\n")


# ============================================================================
# Run setup when imported
# ============================================================================

if __name__ == "__main__":
    """
    Run this file directly to set up the agent:
    python src/utils/setup.py
    """
    setup_agent()
    check_setup()