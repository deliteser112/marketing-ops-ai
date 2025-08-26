"""FastAPI-based API server for Marketing Ops AI Agent.

This module provides REST endpoints for storing email drafts, summaries,
and managing the email processing pipeline.
"""

import asyncio
import datetime
from typing import List, Optional, Dict, Any
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, BackgroundTasks, Depends, status, Query, Path
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.openapi.utils import get_openapi
from pydantic import BaseModel, Field, validator
from typing import List, Optional, Dict, Any
import uvicorn

# Import our services and agents
from services.email_service import EmailService
from services.crm_service import get_user_data
from agents.classifier import classify
from agents.drafter import draft


# ================================
# REST API Models (Pydantic)
# ================================

# Base Response Model
class BaseResponse(BaseModel):
    """Base response model for all API responses."""
    success: bool = True
    message: str = "Operation completed successfully"
    timestamp: str = Field(default_factory=lambda: datetime.datetime.utcnow().isoformat() + "Z")

class ErrorResponse(BaseResponse):
    """Error response model."""
    success: bool = False
    error_code: Optional[str] = None
    details: Optional[Dict[str, Any]] = None

class PaginationMeta(BaseModel):
    """Pagination metadata."""
    total: int
    page: int = 1
    per_page: int = 10
    pages: int
    has_next: bool
    has_prev: bool

# Email Models
class EmailData(BaseModel):
    """Email data structure."""
    email_id: str
    sender: str = Field(..., description="Email sender address")
    subject: str = Field(..., description="Email subject line")
    body: str = Field(..., description="Email body content")
    html_body: Optional[str] = Field(None, description="HTML email content")
    received_at: Optional[str] = Field(None, description="Email received timestamp")
    
    @validator('sender')
    def validate_email(cls, v):
        import re
        if not re.match(r'^[^@]+@[^@]+\.[^@]+$', v):
            raise ValueError('Invalid email format')
        return v

class EmailCreateRequest(BaseModel):
    """Request model for creating/processing emails."""
    sender: str = Field(..., description="Email sender address")
    subject: str = Field(..., description="Email subject line")
    body: str = Field(..., description="Email body content")
    html_body: Optional[str] = Field(None, description="HTML email content")

class EmailResponse(BaseResponse):
    """Email response model."""
    data: EmailData

class EmailListResponse(BaseResponse):
    """Email list response model."""
    data: List[EmailData]
    meta: PaginationMeta

# CRM Models
class CRMData(BaseModel):
    """CRM data structure."""
    name: Optional[str] = Field(None, description="Contact name")
    company: Optional[str] = Field(None, description="Company name")
    past_projects: Optional[int] = Field(0, description="Number of past projects")
    last_contacted: Optional[str] = Field(None, description="Last contact date")
    industry: Optional[str] = Field(None, description="Industry sector")
    budget_range: Optional[str] = Field(None, description="Budget range")

class CRMResponse(BaseResponse):
    """CRM data response model."""
    data: Optional[CRMData]

# Classification Models
class ClassificationRequest(BaseModel):
    """Request model for email classification."""
    email_body: str = Field(..., description="Email content to classify", min_length=1)

class ClassificationResult(BaseModel):
    """Classification result model."""
    classification: str = Field(..., description="Email category")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Classification confidence score")
    reasoning: Optional[str] = Field(None, description="Classification reasoning")

class ClassificationResponse(BaseResponse):
    """Classification response model."""
    data: ClassificationResult

# Draft Models
class DraftRequest(BaseModel):
    """Request model for email draft generation."""
    email_body: str = Field(..., description="Original email content")
    classification: str = Field(..., description="Email classification")
    crm_data: Optional[CRMData] = Field(None, description="CRM context data")

class DraftResult(BaseModel):
    """Draft generation result model."""
    summary: str = Field(..., description="Email summary")
    draft: str = Field(..., description="Generated reply draft")
    tone: str = Field(default="professional", description="Reply tone")
    word_count: int = Field(..., description="Draft word count")

class DraftResponse(BaseResponse):
    """Draft response model."""
    data: DraftResult

# Processed Email Models
class ProcessedEmail(BaseModel):
    """Complete processed email model."""
    id: Optional[int] = Field(None, description="Database ID")
    email_id: str = Field(..., description="Unique email identifier")
    sender: str = Field(..., description="Email sender")
    subject: str = Field(..., description="Email subject")
    body: str = Field(..., description="Email body")
    received_at: str = Field(..., description="Received timestamp")
    processed_at: str = Field(..., description="Processing timestamp")
    
    # Processing results
    classification: Optional[str] = Field(None, description="Email classification")
    classification_confidence: Optional[float] = Field(None, description="Classification confidence")
    
    crm_data: Optional[CRMData] = Field(None, description="Associated CRM data")
    
    summary: Optional[str] = Field(None, description="Email summary")
    draft_reply: Optional[str] = Field(None, description="Generated reply")
    
    status: str = Field(default="pending", description="Processing status")
    error_message: Optional[str] = Field(None, description="Error message if failed")

class ProcessedEmailResponse(BaseResponse):
    """Processed email response model."""
    data: ProcessedEmail

class ProcessedEmailListResponse(BaseResponse):
    """Processed email list response model."""
    data: List[ProcessedEmail]
    meta: PaginationMeta

# System Models
class ServiceStatus(BaseModel):
    """Individual service status."""
    name: str
    status: str  # healthy, unhealthy, unknown
    last_check: str
    details: Optional[Dict[str, Any]] = None

class SystemHealth(BaseModel):
    """System health model."""
    overall_status: str
    version: str = "1.0.0"
    uptime: Optional[str] = None
    services: List[ServiceStatus]

class HealthResponse(BaseResponse):
    """Health check response model."""
    data: SystemHealth

class MetricsData(BaseModel):
    """Metrics data model."""
    total_emails_processed: int
    total_drafts_generated: int
    classification_distribution: Dict[str, int]
    average_processing_time: float
    success_rate: float
    storage_usage: Dict[str, Any]

class MetricsResponse(BaseResponse):
    """Metrics response model."""
    data: MetricsData

# Legacy compatibility model
class EmailDraft(BaseModel):
    """Legacy email draft structure for backward compatibility."""
    email_id: str
    received_at: str
    sender: str = Field(alias="from")
    subject: str
    classification: str
    crm_data: Dict[str, Any] = {}
    summary: str
    draft_reply: str
    status: str = "stored"
    confidence: Optional[float] = None


# In-memory storage for demo purposes
stored_drafts: List[EmailDraft] = []
email_service: Optional[EmailService] = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    global email_service
    
    print("🚀 Starting Marketing Ops AI API Server...")
    
    # Initialize email service
    try:
        email_service = EmailService()
        print("✓ Email service initialized")
    except Exception as e:
        print(f"⚠ Warning: Email service initialization failed: {e}")
        email_service = None
    
    yield
    
    # Cleanup
    if email_service:
        email_service.close()
        print("✓ Email service connection closed")
    
    print("🛑 Marketing Ops AI API Server stopped")


# Create FastAPI application
app = FastAPI(
    title="Marketing Ops AI Agent API",
    description="AI agent system for DesignRush Marketing Operations team",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ================================
# REST API Endpoints
# ================================

@app.get("/", 
         response_model=BaseResponse,
         summary="API Information",
         description="Get API information and available endpoints")
async def get_api_info():
    """API information endpoint."""
    return BaseResponse(
        success=True,
        message="Marketing Ops AI Agent API v1.0.0",
        timestamp=datetime.datetime.utcnow().isoformat() + "Z"
    )


@app.post("/store_draft", response_model=Dict[str, Any])
async def store_draft(draft: EmailDraft):
    """Store email draft and summary data."""
    try:
        # Add timestamp if not present
        if not draft.received_at:
            draft.received_at = datetime.datetime.utcnow().isoformat() + "Z"
        
        # Store the draft
        stored_drafts.append(draft)
        draft_id = len(stored_drafts)
        
        # Log the received data
        print("=" * 80)
        print("Received Email Processing Result:")
        print("=" * 80)
        print(f"Draft ID: {draft_id}")
        print(f"From: {draft.sender}")
        print(f"Subject: {draft.subject}")
        print(f"Classification: {draft.classification}")
        print(f"Summary: {draft.summary}")
        print("=" * 80)
        
        return {
            "status": "success",
            "id": draft_id,
            "message": "Draft stored successfully"
        }
        
    except Exception as e:
        print(f"Error storing draft: {e}")
        raise HTTPException(status_code=400, detail=f"Error storing draft: {str(e)}")


@app.get("/drafts", response_model=Dict[str, Any])
async def get_drafts(
    limit: Optional[int] = 100,
    offset: Optional[int] = 0,
    classification: Optional[str] = None
):
    """Retrieve stored drafts with optional filtering."""
    try:
        # Apply filtering
        filtered_drafts = stored_drafts
        if classification:
            filtered_drafts = [d for d in stored_drafts if d.classification == classification]
        
        # Apply pagination
        paginated_drafts = filtered_drafts[offset:offset + limit]
        
        return {
            "status": "success",
            "total": len(stored_drafts),
            "filtered_total": len(filtered_drafts),
            "limit": limit,
            "offset": offset,
            "data": [draft.dict() for draft in paginated_drafts]
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error retrieving drafts: {str(e)}")


@app.get("/drafts/{draft_id}", response_model=Dict[str, Any])
async def get_draft(draft_id: int):
    """Get a specific draft by ID."""
    try:
        if draft_id < 1 or draft_id > len(stored_drafts):
            raise HTTPException(status_code=404, detail="Draft not found")
        
        draft = stored_drafts[draft_id - 1]
        return {
            "status": "success",
            "data": draft.dict()
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error retrieving draft: {str(e)}")


@app.post("/classify", response_model=EmailClassificationResponse)
async def classify_email(request: EmailClassificationRequest):
    """Classify email content using AI."""
    try:
        classification = classify(request.email_body)
        
        return EmailClassificationResponse(
            classification=classification,
            confidence=0.85  # Mock confidence score
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Classification failed: {str(e)}")


@app.post("/draft", response_model=EmailDraftResponse)
async def draft_email(request: EmailDraftRequest):
    """Generate email draft based on content and classification."""
    try:
        draft_result = draft(
            request.email_body,
            request.classification,
            request.crm_data
        )
        
        return EmailDraftResponse(
            summary=draft_result["summary"],
            draft=draft_result["draft"]
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Draft generation failed: {str(e)}")


@app.get("/crm/{email_address}", response_model=Dict[str, Any])
async def get_crm_data(email_address: str):
    """Get CRM data for an email address."""
    try:
        crm_data = get_user_data(email_address)
        
        if crm_data:
            return {
                "status": "success",
                "data": crm_data
            }
        else:
            return {
                "status": "not_found",
                "data": None,
                "message": f"No CRM data found for {email_address}"
            }
            
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"CRM lookup failed: {str(e)}")


@app.get("/health", response_model=HealthResponse)
async def health_check():
    """Comprehensive health check endpoint."""
    global email_service
    
    services = {}
    
    # Check email service
    if email_service:
        try:
            # Simple connectivity test
            services["email"] = "healthy"
        except Exception:
            services["email"] = "unhealthy"
    else:
        services["email"] = "not_initialized"
    
    # Check LLM service
    try:
        from config import get_langchain_llm
        llm = get_langchain_llm()
        services["llm"] = "healthy"
    except Exception:
        services["llm"] = "unhealthy"
    
    overall_status = "healthy" if all(
        status in ["healthy", "not_initialized"] for status in services.values()
    ) else "unhealthy"
    
    return HealthResponse(
        status=overall_status,
        timestamp=datetime.datetime.utcnow().isoformat() + "Z",
        total_drafts_stored=len(stored_drafts),
        services=services
    )


@app.get("/metrics", response_model=Dict[str, Any])
async def get_metrics():
    """Get system metrics."""
    try:
        # Calculate classification distribution
        classifications = {}
        for draft in stored_drafts:
            classification = draft.classification
            classifications[classification] = classifications.get(classification, 0) + 1
        
        return {
            "total_drafts": len(stored_drafts),
            "classification_distribution": classifications,
            "storage_usage": {
                "drafts_in_memory": len(stored_drafts)
            },
            "timestamp": datetime.datetime.utcnow().isoformat() + "Z"
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Metrics collection failed: {str(e)}")


@app.post("/process_email", response_model=Dict[str, Any])
async def process_email_endpoint(
    email_data: EmailData,
    background_tasks: BackgroundTasks
):
    """Process a single email through the complete pipeline."""
    try:
        # Add to background processing
        background_tasks.add_task(process_email_background, email_data.dict())
        
        return {
            "status": "accepted",
            "email_id": email_data.email_id,
            "message": "Email processing started"
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Email processing failed: {str(e)}")


async def process_email_background(email_data: Dict[str, Any]):
    """Background task for processing emails."""
    try:
        # Step 1: Classify
        classification = classify(email_data["body"])
        
        # Step 2: Get CRM data
        crm_data = get_user_data(email_data["sender"])
        
        # Step 3: Draft reply
        draft_result = draft(email_data["body"], classification, crm_data)
        
        # Step 4: Store result
        email_draft = EmailDraft(
            email_id=email_data["email_id"],
            received_at=email_data.get("received_at") or datetime.datetime.utcnow().isoformat() + "Z",
            sender=email_data["sender"],
            subject=email_data["subject"],
            classification=classification,
            crm_data=crm_data or {},
            summary=draft_result["summary"],
            draft_reply=draft_result["draft"]
        )
        
        stored_drafts.append(email_draft)
        
        print(f"✓ Successfully processed email {email_data['email_id']} in background")
        
    except Exception as e:
        print(f"✗ Background processing failed for email {email_data.get('email_id', 'unknown')}: {e}")


def run_server():
    """Run the FastAPI server."""
    uvicorn.run(
        "api.main:app",
        host="0.0.0.0",
        port=8000,
        reload=False,
        log_level="info"
    )


if __name__ == "__main__":
    print("Starting FastAPI server...")
    print("Available endpoints:")
    print("  POST /store_draft - Store email drafts")
    print("  POST /classify - Classify emails")
    print("  POST /draft - Generate drafts")
    print("  GET /drafts - View stored drafts")
    print("  GET /health - Health check")
    print("  GET /docs - API documentation")
    print("\nServer running on http://localhost:8000")
    print("API docs available at http://localhost:8000/docs")
    print("Press Ctrl+C to stop")
    
    run_server()
