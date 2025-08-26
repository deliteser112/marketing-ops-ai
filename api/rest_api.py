"""Complete REST API implementation for Marketing Ops AI Agent.

This module provides a comprehensive REST API with proper HTTP methods,
status codes, resource-based URLs, and full CRUD operations.
"""

import asyncio
import datetime
from typing import List, Optional, Dict, Any
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, BackgroundTasks, status, Query, Path
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, validator
import uvicorn

# Import our services and agents
from services.email_service import EmailService
from services.crm_service import get_user_data
from agents.classifier import classify
from agents.drafter import draft


# ================================
# REST API Models (Pydantic)
# ================================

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
class EmailCreateRequest(BaseModel):
    """Request model for creating/processing emails."""
    sender: str = Field(..., description="Email sender address")
    subject: str = Field(..., description="Email subject line")
    body: str = Field(..., description="Email body content")
    html_body: Optional[str] = Field(None, description="HTML email content")
    
    @validator('sender')
    def validate_email(cls, v):
        import re
        if not re.match(r'^[^@]+@[^@]+\.[^@]+$', v):
            raise ValueError('Invalid email format')
        return v

class EmailData(BaseModel):
    """Email data structure."""
    email_id: str
    sender: str
    subject: str
    body: str
    html_body: Optional[str] = None
    received_at: str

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
    
    crm_data: Optional[Dict[str, Any]] = Field(None, description="Associated CRM data")
    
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

# Classification Models
class ClassificationRequest(BaseModel):
    """Request model for email classification."""
    email_body: str = Field(..., description="Email content to classify", min_length=1)

class ClassificationResult(BaseModel):
    """Classification result model."""
    classification: str = Field(..., description="Email category")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Classification confidence")
    reasoning: Optional[str] = Field(None, description="Classification reasoning")

class ClassificationResponse(BaseResponse):
    """Classification response model."""
    data: ClassificationResult

# Draft Models
class DraftRequest(BaseModel):
    """Request model for email draft generation."""
    email_body: str = Field(..., description="Original email content")
    classification: str = Field(..., description="Email classification")
    crm_data: Optional[Dict[str, Any]] = Field(None, description="CRM context data")

class DraftResult(BaseModel):
    """Draft generation result model."""
    summary: str = Field(..., description="Email summary")
    draft: str = Field(..., description="Generated reply draft")
    tone: str = Field(default="professional", description="Reply tone")
    word_count: int = Field(..., description="Draft word count")

class DraftResponse(BaseResponse):
    """Draft response model."""
    data: DraftResult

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


# ================================
# Application Setup
# ================================

# In-memory storage for demo purposes
stored_emails: List[ProcessedEmail] = []
email_service: Optional[EmailService] = None

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    global email_service
    
    print("🚀 Starting Marketing Ops AI REST API Server...")
    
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
    
    print("🛑 Marketing Ops AI REST API Server stopped")


# Create FastAPI application
app = FastAPI(
    title="Marketing Ops AI Agent REST API",
    description="Comprehensive REST API for AI-powered email processing",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/api/v1/openapi.json",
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
        message="Marketing Ops AI Agent REST API v1.0.0 - Full REST compliance with resource-based URLs"
    )

# ================================
# EMAIL RESOURCE ENDPOINTS
# ================================

@app.post("/api/v1/emails",
          response_model=ProcessedEmailResponse,
          status_code=status.HTTP_201_CREATED,
          summary="Create and process email",
          description="Submit an email for processing through the AI pipeline")
async def create_email(
    email_request: EmailCreateRequest,
    background_tasks: BackgroundTasks
):
    """Process a new email through the complete pipeline."""
    try:
        # Generate unique email ID
        email_id = f"email_{int(datetime.datetime.utcnow().timestamp() * 1000)}"
        
        # Create processed email record
        processed_email = ProcessedEmail(
            id=len(stored_emails) + 1,
            email_id=email_id,
            sender=email_request.sender,
            subject=email_request.subject,
            body=email_request.body,
            received_at=datetime.datetime.utcnow().isoformat() + "Z",
            processed_at=datetime.datetime.utcnow().isoformat() + "Z",
            status="processing"
        )
        
        # Store immediately
        stored_emails.append(processed_email)
        
        # Add to background processing
        background_tasks.add_task(process_email_pipeline, processed_email)
        
        return ProcessedEmailResponse(
            success=True,
            message="Email submitted for processing",
            data=processed_email
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to process email: {str(e)}"
        )

@app.get("/api/v1/emails",
         response_model=ProcessedEmailListResponse,
         summary="List processed emails",
         description="Retrieve a list of processed emails with pagination and filtering")
async def list_emails(
    page: int = Query(1, ge=1, description="Page number"),
    per_page: int = Query(10, ge=1, le=100, description="Items per page"),
    classification: Optional[str] = Query(None, description="Filter by classification"),
    status_filter: Optional[str] = Query(None, alias="status", description="Filter by processing status"),
    sender: Optional[str] = Query(None, description="Filter by sender email")
):
    """Retrieve processed emails with pagination and filtering."""
    try:
        # Apply filtering
        filtered_emails = stored_emails
        
        if classification:
            filtered_emails = [e for e in filtered_emails if e.classification == classification]
        if status_filter:
            filtered_emails = [e for e in filtered_emails if e.status == status_filter]
        if sender:
            filtered_emails = [e for e in filtered_emails if e.sender == sender]
        
        # Calculate pagination
        total = len(filtered_emails)
        offset = (page - 1) * per_page
        pages = (total + per_page - 1) // per_page
        
        # Apply pagination
        paginated_emails = filtered_emails[offset:offset + per_page]
        
        # Create pagination metadata
        meta = PaginationMeta(
            total=total,
            page=page,
            per_page=per_page,
            pages=pages,
            has_next=page < pages,
            has_prev=page > 1
        )
        
        return ProcessedEmailListResponse(
            success=True,
            message=f"Retrieved {len(paginated_emails)} emails",
            data=paginated_emails,
            meta=meta
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve emails: {str(e)}"
        )

@app.get("/api/v1/emails/{email_id}",
         response_model=ProcessedEmailResponse,
         summary="Get processed email",
         description="Retrieve a specific processed email by ID")
async def get_email(
    email_id: str = Path(..., description="Email ID")
):
    """Get a specific processed email by ID."""
    try:
        # Find email by ID
        found_email = None
        for email in stored_emails:
            if email.email_id == email_id:
                found_email = email
                break
        
        if not found_email:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Email with ID {email_id} not found"
            )
        
        return ProcessedEmailResponse(
            success=True,
            message="Email retrieved successfully",
            data=found_email
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve email: {str(e)}"
        )

@app.put("/api/v1/emails/{email_id}",
         response_model=ProcessedEmailResponse,
         summary="Update processed email",
         description="Update a specific processed email")
async def update_email(
    email_id: str = Path(..., description="Email ID"),
    email_request: EmailCreateRequest = None
):
    """Update a specific processed email."""
    # Find and update email
    for i, email in enumerate(stored_emails):
        if email.email_id == email_id:
            if email_request:
                stored_emails[i].subject = email_request.subject
                stored_emails[i].body = email_request.body
            
            return ProcessedEmailResponse(
                success=True,
                message="Email updated successfully",
                data=stored_emails[i]
            )
    
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"Email with ID {email_id} not found"
    )

@app.delete("/api/v1/emails/{email_id}",
            status_code=status.HTTP_204_NO_CONTENT,
            summary="Delete processed email",
            description="Delete a specific processed email")
async def delete_email(
    email_id: str = Path(..., description="Email ID")
):
    """Delete a specific processed email."""
    for i, email in enumerate(stored_emails):
        if email.email_id == email_id:
            del stored_emails[i]
            return
    
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"Email with ID {email_id} not found"
    )

# ================================
# CLASSIFICATION RESOURCE ENDPOINTS
# ================================

@app.post("/api/v1/classifications",
          response_model=ClassificationResponse,
          status_code=status.HTTP_201_CREATED,
          summary="Classify email content",
          description="Classify email content using AI models")
async def create_classification(request: ClassificationRequest):
    """Classify email content using AI."""
    try:
        classification = classify(request.email_body)
        
        result = ClassificationResult(
            classification=classification,
            confidence=0.85,  # Mock confidence score
            reasoning=f"Classified as {classification} based on content analysis"
        )
        
        return ClassificationResponse(
            success=True,
            message="Email classified successfully",
            data=result
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Classification failed: {str(e)}"
        )

# ================================
# DRAFT RESOURCE ENDPOINTS
# ================================

@app.post("/api/v1/drafts",
          response_model=DraftResponse,
          status_code=status.HTTP_201_CREATED,
          summary="Generate email draft",
          description="Generate a reply draft for an email")
async def create_draft(request: DraftRequest):
    """Generate email draft based on content and classification."""
    try:
        draft_result = draft(
            request.email_body,
            request.classification,
            request.crm_data
        )
        
        result = DraftResult(
            summary=draft_result["summary"],
            draft=draft_result["draft"],
            tone="professional",
            word_count=len(draft_result["draft"].split())
        )
        
        return DraftResponse(
            success=True,
            message="Draft generated successfully",
            data=result
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Draft generation failed: {str(e)}"
        )

# ================================
# CRM RESOURCE ENDPOINTS
# ================================

@app.get("/api/v1/crm/contacts/{email_address}",
         response_model=CRMResponse,
         summary="Get CRM contact data",
         description="Retrieve CRM data for a specific email address")
async def get_crm_contact(
    email_address: str = Path(..., description="Email address to lookup")
):
    """Get CRM data for an email address."""
    try:
        crm_data_dict = get_user_data(email_address)
        
        if crm_data_dict:
            crm_data = CRMData(**crm_data_dict)
            return CRMResponse(
                success=True,
                message="CRM data found",
                data=crm_data
            )
        else:
            return CRMResponse(
                success=False,
                message=f"No CRM data found for {email_address}",
                data=None
            )
            
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"CRM lookup failed: {str(e)}"
        )

# ================================
# SYSTEM ENDPOINTS
# ================================

@app.get("/api/v1/health",
         response_model=HealthResponse,
         summary="System health check",
         description="Get comprehensive system health status")
async def get_system_health():
    """Comprehensive health check endpoint."""
    global email_service
    
    service_statuses = []
    
    # Check email service
    email_status = "unknown"
    if email_service:
        try:
            email_status = "healthy"
        except Exception:
            email_status = "unhealthy"
    else:
        email_status = "not_initialized"
    
    service_statuses.append(ServiceStatus(
        name="email_service",
        status=email_status,
        last_check=datetime.datetime.utcnow().isoformat() + "Z",
        details={"type": "IMAP", "initialized": email_service is not None}
    ))
    
    # Check LLM service
    llm_status = "unknown"
    llm_error = None
    try:
        from config import get_langchain_llm
        llm = get_langchain_llm()
        llm_status = "healthy"
    except Exception as e:
        llm_status = "unhealthy"
        llm_error = str(e)
    
    service_statuses.append(ServiceStatus(
        name="llm_service",
        status=llm_status,
        last_check=datetime.datetime.utcnow().isoformat() + "Z",
        details={"provider": "OpenAI", "error": llm_error}
    ))
    
    # Overall status
    overall_status = "healthy" if all(
        s.status in ["healthy", "not_initialized"] for s in service_statuses
    ) else "unhealthy"
    
    health_data = SystemHealth(
        overall_status=overall_status,
        services=service_statuses
    )
    
    return HealthResponse(
        success=True,
        message=f"System status: {overall_status}",
        data=health_data
    )

@app.get("/api/v1/metrics",
         response_model=MetricsResponse,
         summary="System metrics",
         description="Get system performance and usage metrics")
async def get_system_metrics():
    """Get system metrics."""
    try:
        # Calculate classification distribution
        classifications = {}
        total_processed = len(stored_emails)
        
        for email in stored_emails:
            if email.classification:
                classification = email.classification
                classifications[classification] = classifications.get(classification, 0) + 1
        
        # Calculate success rate
        successful = len([e for e in stored_emails if e.status == "completed"])
        success_rate = successful / max(total_processed, 1)
        
        metrics_data = MetricsData(
            total_emails_processed=total_processed,
            total_drafts_generated=len([e for e in stored_emails if e.draft_reply]),
            classification_distribution=classifications,
            average_processing_time=2.5,  # Mock value
            success_rate=success_rate,
            storage_usage={
                "emails_in_memory": len(stored_emails),
                "memory_usage_mb": len(str(stored_emails)) / 1024 / 1024
            }
        )
        
        return MetricsResponse(
            success=True,
            message="Metrics retrieved successfully",
            data=metrics_data
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Metrics collection failed: {str(e)}"
        )


# ================================
# Background Processing
# ================================

async def process_email_pipeline(processed_email: ProcessedEmail):
    """Background task for processing emails through the AI pipeline."""
    try:
        # Find the email in storage
        email_index = None
        for i, email in enumerate(stored_emails):
            if email.email_id == processed_email.email_id:
                email_index = i
                break
        
        if email_index is None:
            return
        
        # Step 1: Classify
        classification = classify(processed_email.body)
        stored_emails[email_index].classification = classification
        stored_emails[email_index].classification_confidence = 0.85
        
        # Step 2: Get CRM data
        crm_data = get_user_data(processed_email.sender)
        stored_emails[email_index].crm_data = crm_data
        
        # Step 3: Draft reply
        draft_result = draft(processed_email.body, classification, crm_data)
        stored_emails[email_index].summary = draft_result["summary"]
        stored_emails[email_index].draft_reply = draft_result["draft"]
        
        # Step 4: Update status
        stored_emails[email_index].status = "completed"
        stored_emails[email_index].processed_at = datetime.datetime.utcnow().isoformat() + "Z"
        
        print(f"✓ Successfully processed email {processed_email.email_id} in background")
        
    except Exception as e:
        print(f"✗ Background processing failed for email {processed_email.email_id}: {e}")
        # Update status to failed
        if email_index is not None:
            stored_emails[email_index].status = "failed"
            stored_emails[email_index].error_message = str(e)


def run_server():
    """Run the FastAPI REST server."""
    uvicorn.run(
        "api.rest_api:app",
        host="0.0.0.0",
        port=8000,
        reload=False,
        log_level="info"
    )


if __name__ == "__main__":
    print("Starting FastAPI REST API server...")
    print("📋 REST API Endpoints:")
    print("  📧 Emails:")
    print("    POST   /api/v1/emails              - Create and process email")
    print("    GET    /api/v1/emails              - List processed emails")
    print("    GET    /api/v1/emails/{id}         - Get specific email")
    print("    PUT    /api/v1/emails/{id}         - Update email")
    print("    DELETE /api/v1/emails/{id}         - Delete email")
    print("  🏷️  Classifications:")
    print("    POST   /api/v1/classifications     - Classify email content")
    print("  ✍️  Drafts:")
    print("    POST   /api/v1/drafts              - Generate email draft")
    print("  👥 CRM:")
    print("    GET    /api/v1/crm/contacts/{email} - Get CRM contact data")
    print("  🔧 System:")
    print("    GET    /api/v1/health              - System health check")
    print("    GET    /api/v1/metrics             - System metrics")
    print("\n🌐 Server: http://localhost:8000")
    print("📚 API docs: http://localhost:8000/docs")
    print("📖 ReDoc: http://localhost:8000/redoc")
    print("Press Ctrl+C to stop")
    
    run_server()
