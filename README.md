# Marketing Ops AI Agent

## Overview
This is a FastAPI-based AI agent system for monitoring IMAP inboxes, classifying emails, enriching with CRM data, drafting replies, and storing results via REST API. Built with modern cloud-native technologies including FastAPI, Kubernetes, and Helm. Uses LangChain for LLM orchestration, with full container and Kubernetes support.

## 🚀 Quick Start

### Local Development
```bash
# 1. Clone and setup
git clone https://github.com/deliteser112/marketing-ops-ai.git
cd marketing-ops-ai

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure environment
cp env.example .env
# Edit .env with your credentials

# 4. Run with Docker Compose
docker-compose up -d

# 5. Access services
# - FastAPI API: http://localhost:8000
# - API Docs: http://localhost:8000/docs
# - Mock API: http://localhost:5000
```

### Kubernetes Deployment
```bash
# Quick deployment
./k8s/deploy.sh

# Or with Helm
helm install marketing-ops-ai ./helm/marketing-ops-ai \
  --set secrets.openaiApiKey="$(echo -n 'your-key' | base64)" \
  --set secrets.imapUsername="$(echo -n 'user@example.com' | base64)" \
  --set secrets.imapPassword="$(echo -n 'password' | base64)"
```

## 🏗️ Architecture

### FastAPI Services
- **Main API** (`api/main.py`): Comprehensive REST API with auto-generated docs
- **Mock API** (`api/mock_server.py`): Lightweight testing server
- **Background Worker** (`main.py`): Email processing pipeline

### Components
```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   FastAPI API   │───▶│ Email Classifier│───▶│  CRM Enricher   │
└─────────────────┘    └─────────────────┘    └─────────────────┘
         │                       │                       │
         ▼                       ▼                       ▼
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│ Background Tasks│    │ Reply Drafter   │    │   Data Storage  │
└─────────────────┘    └─────────────────┘    └─────────────────┘
```

## 📚 API Documentation

### FastAPI Endpoints

**Core Endpoints:**
- `GET /` - API information
- `GET /health` - Health check with service status
- `GET /docs` - Interactive API documentation
- `GET /metrics` - System metrics

**Email Processing:**
- `POST /classify` - Classify email content
- `POST /draft` - Generate email draft
- `POST /store_draft` - Store processed email
- `POST /process_email` - Complete pipeline processing

**Data Access:**
- `GET /drafts` - List stored drafts (with filtering)
- `GET /drafts/{id}` - Get specific draft
- `GET /crm/{email}` - Get CRM data for email address

### Request/Response Models
```python
# Email Classification
POST /classify
{
  "email_body": "Hi, we need a quote for our website..."
}
# Response: {"classification": "MARKETPLACE_PROJECT_INQUIRY", "confidence": 0.85}

# Email Draft Generation
POST /draft
{
  "email_body": "...",
  "classification": "MARKETPLACE_PROJECT_INQUIRY",
  "crm_data": {"name": "John", "company": "Acme Inc."}
}
# Response: {"summary": "...", "draft": "..."}
```

## 🐳 Container & Kubernetes

### Docker
```bash
# Build image
docker build -t marketing-ops-ai:latest .

# Run FastAPI server
docker run -p 8000:8000 marketing-ops-ai:latest

# Run with docker-compose
docker-compose up -d
```

### Kubernetes Features
- **Multi-service deployment**: API, Worker, Mock API
- **Horizontal Pod Autoscaling**: CPU/Memory based scaling
- **Health checks**: Liveness and readiness probes
- **ConfigMaps & Secrets**: Secure configuration management
- **Ingress**: Load balancing and SSL termination
- **Service accounts**: RBAC security

### Helm Chart
```bash
# Install with custom values
helm install my-release ./helm/marketing-ops-ai \
  --set api.replicaCount=3 \
  --set ingress.enabled=true \
  --set ingress.hosts[0].host=api.mydomain.com

# Upgrade
helm upgrade my-release ./helm/marketing-ops-ai

# Uninstall
helm uninstall my-release
```

## ⚙️ Configuration

### Environment Variables
```bash
# Core Configuration
OPENAI_API_KEY=your_openai_key_here          # Required
ANTHROPIC_API_KEY=your_anthropic_key_here    # Optional
LLM_PROVIDER=openai                          # openai|anthropic|local

# Email Configuration
IMAP_HOST=imap.gmail.com
IMAP_USER=your_username@example.com
IMAP_PASSWORD=your_password_here
IMAP_FOLDER=INBOX
IMAP_CHECK_INTERVAL=30

# API Configuration
API_HOST=0.0.0.0
API_PORT=8000
MOCK_API_URL=http://localhost:5000/store_draft
POLL_INTERVAL_SEC=30

# Logging & Environment
LOG_LEVEL=INFO                               # DEBUG|INFO|WARNING|ERROR
LOG_FORMAT=json                              # json|console
ENVIRONMENT=development                      # development|production
```

### LLM Provider Switching
```python
# Configured via LLM_PROVIDER environment variable
# Supports: OpenAI (default), Anthropic, local Ollama

# Install additional providers:
pip install langchain-anthropic  # For Anthropic
pip install langchain-ollama     # For local LLMs
```

## 🧪 Testing & Development

### Local Testing
```bash
# Run tests
python -m pytest tests/ -v

# Run with dry-run mode
python main.py --dry-run

# Test API endpoints
curl http://localhost:8000/health
curl -X POST http://localhost:8000/classify \
  -H "Content-Type: application/json" \
  -d '{"email_body": "Hi, need help with website design"}'
```

### Sample Emails
See `tests/sample_emails.txt` for test email examples covering all classification categories.

## 🚀 Production Deployment

### Security Checklist
- [ ] Use secrets management (Kubernetes Secrets, HashiCorp Vault)
- [ ] Enable HTTPS/TLS with valid certificates
- [ ] Configure proper RBAC for service accounts
- [ ] Set resource limits and requests
- [ ] Enable network policies
- [ ] Use non-root containers
- [ ] Regular security scanning

### Monitoring & Observability
```bash
# Health monitoring
kubectl get pods -n marketing-ops-ai
kubectl logs -f deployment/marketing-ops-ai-api -n marketing-ops-ai

# Metrics endpoint
curl http://localhost:8000/metrics
```

### Scaling
```bash
# Manual scaling
kubectl scale deployment marketing-ops-ai-api --replicas=5 -n marketing-ops-ai

# Auto-scaling (HPA configured)
# Scales based on CPU (70%) and Memory (80%) utilization
```

## 🔧 Extensibility

### Adding New Classification Categories
1. Update `agents/classifier.py` prompt
2. Add handling logic in `agents/drafter.py`
3. Update API models if needed

### Custom LLM Providers
```python
# Add to config.py
elif provider == "custom":
    from your_custom_provider import CustomLLM
    return CustomLLM(api_key=os.getenv("CUSTOM_API_KEY"))
```

### Adding New Endpoints
```python
# In api/main.py
@app.post("/your_endpoint")
async def your_endpoint(request: YourModel):
    # Implementation
    return {"result": "success"}
```

## 🐞 Troubleshooting

### Common Issues
1. **Container won't start**: Check environment variables and secrets
2. **Health check failing**: Verify service dependencies
3. **IMAP connection issues**: Validate credentials and network access
4. **LLM API errors**: Check API keys and rate limits

### Debug Commands
```bash
# Container logs
docker logs marketing-ops-ai-api
kubectl logs -f deployment/marketing-ops-ai-api -n marketing-ops-ai

# Health checks
curl http://localhost:8000/health
kubectl get events -n marketing-ops-ai

# Port forwarding
kubectl port-forward svc/marketing-ops-ai-api-service 8000:8000 -n marketing-ops-ai
```

## 📋 Requirements

- **Python**: 3.11+
- **Docker**: 20.10+
- **Kubernetes**: 1.24+ (for K8s deployment)
- **Helm**: 3.8+ (for Helm deployment)

## 📄 License

This project is licensed under the MIT License - see the LICENSE file for details.

---

**Built with FastAPI + Kubernetes for DesignRush Marketing Operations Team**  
*Modern, scalable, cloud-native email processing automation*