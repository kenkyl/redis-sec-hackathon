# """
# LangGraph workflow - connects all nodes together.
# """
# from langgraph.graph import StateGraph, END
# from langgraph.checkpoint.memory import MemorySaver
# from src.agent.state import TicketState
# from src.agent.nodes import (
#     classify_ticket,
#     search_similar_tickets,
#     prioritize_ticket,
#     route_ticket,
#     generate_response
# )
# from src.utils.logger import logger

# # Global agent instance
# _agent = None


# def create_agent():
#     """
#     Create the LangGraph workflow.
    
#     Flow: classify → search → prioritize → route → generate → END
#     """
#     logger.info("Creating LangGraph agent workflow...")
    
#     # Create the graph
#     workflow = StateGraph(TicketState)
    
#     # Add nodes
#     workflow.add_node("classify", classify_ticket)
#     workflow.add_node("search", search_similar_tickets)
#     workflow.add_node("prioritize", prioritize_ticket)
#     workflow.add_node("route", route_ticket)
#     workflow.add_node("generate", generate_response)
    
#     # Define the flow
#     workflow.set_entry_point("classify")
#     workflow.add_edge("classify", "search")
#     workflow.add_edge("search", "prioritize")
#     workflow.add_edge("prioritize", "route")
#     workflow.add_edge("route", "generate")
#     workflow.add_edge("generate", END)
    
#     # Compile with checkpointer
#     # Using MemorySaver for simplicity (can switch to RedisSaver later)
#     checkpointer = MemorySaver()
#     app = workflow.compile(checkpointer=checkpointer)
    
#     logger.info("✓ Agent workflow created successfully")
#     return app


# def get_agent():
#     """Get or create the agent instance."""
#     global _agent
#     if _agent is None:
#         _agent = create_agent()
#     return _agent


# def process_ticket(initial_state: dict) -> dict:
#     """
#     Main entry point - called from Flask API.
    
#     Args:
#         initial_state: Dictionary with ticket data from API
        
#     Returns:
#         Final state after all nodes have processed
#     """
#     agent = get_agent()
    
#     logger.info(f"\n{'='*70}")
#     logger.info(f"🎫 Processing Ticket: {initial_state['ticket_id']}")
#     logger.info(f"{'='*70}")
    
#     try:
#         # Configure the agent run
#         config = {
#             "configurable": {
#                 "thread_id": initial_state['ticket_id']
#             }
#         }
        
#         # Invoke the agent - this runs all nodes in sequence
#         final_state = agent.invoke(initial_state, config)
        
#         logger.info(f"{'='*70}")
#         logger.info(f"✓ Ticket Processed: {initial_state['ticket_id']}")
#         logger.info(f"  Status: {final_state.get('status', 'unknown')}")
#         logger.info(f"  Steps: {' → '.join(final_state.get('processing_steps', []))}")
#         logger.info(f"{'='*70}\n")
        
#         return final_state
        
#     except Exception as e:
#         logger.error(f"✗ Error processing ticket {initial_state['ticket_id']}: {e}")
        
#         # Return error state
#         initial_state['status'] = 'error'
#         initial_state['error'] = str(e)
#         return initial_state