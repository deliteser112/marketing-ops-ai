"""Simple FastAPI-based mock API server for storing email drafts and summaries.

This is a lightweight version of the main API for testing purposes.
"""

import datetime
from typing import List, Dict, Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import uvicorn


class EmailDraft(BaseModel):
    """Email draft model."""
    email_id: str
    received_at: str
    sender: str = None
    subject: str
    classification: str
    crm_data: Dict[str, Any] = {}
    summary: str
    draft_reply: str
    status: str = "stored"


# In-memory storage for demo purposes
stored_data: List[Dict[str, Any]] = []

# Create FastAPI app
app = FastAPI(
    title="Marketing Ops AI - Mock API Server",
    version="1.0.0",
    description="Simple mock server for testing email processing"
)


@app.post("/store_draft")
async def store_draft(data: Dict[str, Any]):
    """Store email draft and summary data."""
    try:
        # Add timestamp if not present
        if "received_at" not in data:
            data["received_at"] = datetime.datetime.utcnow().isoformat() + "Z"
        
        # Store the data
        stored_data.append(data)
        
        # Log the received data
        print("=" * 80)
        print("Received Email Processing Result:")
        print("=" * 80)
        import json
        print(json.dumps(data, indent=2))
        print("=" * 80)
        
        return {"status": "success", "id": len(stored_data)}
        
    except Exception as e:
        print(f"Error storing draft: {e}")
        raise HTTPException(status_code=400, detail=f"Error storing draft: {str(e)}")


@app.get("/drafts")
async def get_drafts():
    """Retrieve all stored drafts (for testing purposes)."""
    return {
        "status": "success",
        "count": len(stored_data),
        "data": stored_data
    }


@app.get("/health")
async def health_check():
    """Simple health check endpoint."""
    return {
        "status": "healthy",
        "timestamp": datetime.datetime.utcnow().isoformat() + "Z",
        "total_drafts_stored": len(stored_data)
    }


@app.get("/")
async def index():
    """API information endpoint."""
    return {
        "name": "Marketing Ops AI - Mock API Server",
        "version": "1.0.0",
        "endpoints": {
            "POST /store_draft": "Store email draft and summary",
            "GET /drafts": "Retrieve all stored drafts",
            "GET /health": "Health check"
        },
        "total_drafts_stored": len(stored_data)
    }


if __name__ == "__main__":
    print("Starting FastAPI Mock API Server...")
    print("Available endpoints:")
    print("  POST /store_draft - Store email drafts")
    print("  GET /drafts - View stored drafts")
    print("  GET /health - Health check")
    print("  GET / - API info")
    print("\nServer running on http://localhost:5000")
    print("API docs available at http://localhost:5000/docs")
    print("Press Ctrl+C to stop")
    
    uvicorn.run(app, host="0.0.0.0", port=5000)
