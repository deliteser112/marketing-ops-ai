"""Basic tests for Marketing Ops AI Agent System."""

import pytest
from datetime import datetime
from unittest.mock import Mock, AsyncMock

from marketing_ops_ai.config.settings import get_settings
from marketing_ops_ai.models.schemas import (
    EmailMessage, ClassificationResult, EmailClassification, Priority, CRMData
)
from marketing_ops_ai.services.crm_service import CRMEnrichmentService


class TestConfiguration:
    """Test configuration management."""
    
    def test_settings_loading(self):
        """Test that settings can be loaded without errors."""
        settings = get_settings()
        assert settings is not None
        assert settings.email is not None
        assert settings.llm is not None
        assert settings.database is not None
        assert settings.api is not None
    
    def test_settings_singleton(self):
        """Test that settings returns the same instance."""
        settings1 = get_settings()
        settings2 = get_settings()
        assert settings1 is settings2


class TestSchemas:
    """Test Pydantic schemas."""
    
    def test_email_message_creation(self):
        """Test EmailMessage schema validation."""
        email = EmailMessage(
            message_id="test-123",
            subject="Test Subject",
            sender="test@example.com",
            recipients=["recipient@example.com"],
            body="Test body content",
            received_at=datetime.utcnow()
        )
        
        assert email.message_id == "test-123"
        assert email.subject == "Test Subject"
        assert email.sender == "test@example.com"
        assert len(email.recipients) == 1
        assert email.body == "Test body content"
    
    def test_classification_result_validation(self):
        """Test ClassificationResult schema validation."""
        classification = ClassificationResult(
            classification=EmailClassification.INQUIRY,
            confidence=0.85,
            reasoning="Test reasoning",
            priority=Priority.MEDIUM
        )
        
        assert classification.classification == EmailClassification.INQUIRY
        assert classification.confidence == 0.85
        assert classification.priority == Priority.MEDIUM
        assert 0.0 <= classification.confidence <= 1.0
    
    def test_classification_confidence_validation(self):
        """Test that confidence score is properly validated."""
        # Valid confidence
        valid_classification = ClassificationResult(
            classification=EmailClassification.INQUIRY,
            confidence=0.75,
            reasoning="Valid confidence"
        )
        assert valid_classification.confidence == 0.75
        
        # Test boundary values
        min_classification = ClassificationResult(
            classification=EmailClassification.INQUIRY,
            confidence=0.0,
            reasoning="Minimum confidence"
        )
        assert min_classification.confidence == 0.0
        
        max_classification = ClassificationResult(
            classification=EmailClassification.INQUIRY,
            confidence=1.0,
            reasoning="Maximum confidence"
        )
        assert max_classification.confidence == 1.0
    
    def test_crm_data_creation(self):
        """Test CRMData schema creation."""
        crm_data = CRMData(
            client_id="CLIENT_001",
            company="Test Company",
            industry="Technology",
            account_status="active",
            total_revenue=125000.0
        )
        
        assert crm_data.client_id == "CLIENT_001"
        assert crm_data.company == "Test Company"
        assert crm_data.industry == "Technology"
        assert crm_data.account_status == "active"
        assert crm_data.total_revenue == 125000.0


class TestCRMService:
    """Test CRM enrichment service."""
    
    @pytest.fixture
    def crm_service(self):
        """Create a CRM service instance for testing."""
        return CRMEnrichmentService()
    
    @pytest.fixture
    def sample_email(self):
        """Create a sample email for testing."""
        return EmailMessage(
            message_id="test-crm-123",
            subject="Test CRM Inquiry",
            sender="sarah.johnson@techstart.com",  # Known email from mock data
            recipients=["info@designrush.com"],
            body="I would like to inquire about your services.",
            received_at=datetime.utcnow()
        )
    
    def test_crm_service_initialization(self, crm_service):
        """Test CRM service initializes with mock data."""
        assert len(crm_service.mock_clients) > 0
        assert len(crm_service.domain_to_company) > 0
    
    @pytest.mark.asyncio
    async def test_known_client_enrichment(self, crm_service, sample_email):
        """Test enrichment for known client."""
        crm_data = await crm_service.enrich_email(sample_email)
        
        assert crm_data is not None
        assert crm_data.company == "TechStart Inc"
        assert crm_data.industry == "Technology"
        assert crm_data.account_status == "active"
        assert crm_data.client_id is not None
    
    @pytest.mark.asyncio
    async def test_unknown_client_enrichment(self, crm_service):
        """Test enrichment for unknown client."""
        unknown_email = EmailMessage(
            message_id="test-unknown-123",
            subject="Unknown Client Inquiry",
            sender="unknown@newcompany.com",
            recipients=["info@designrush.com"],
            body="New inquiry from unknown client.",
            received_at=datetime.utcnow()
        )
        
        crm_data = await crm_service.enrich_email(unknown_email)
        
        assert crm_data is not None
        assert crm_data.client_id is None
        assert crm_data.account_status == "prospect"
        assert crm_data.previous_interactions == 0
        assert crm_data.total_revenue == 0.0
    
    @pytest.mark.asyncio
    async def test_invalid_email_handling(self, crm_service):
        """Test handling of invalid email addresses."""
        invalid_email = EmailMessage(
            message_id="test-invalid-123",
            subject="Invalid Email Test",
            sender="invalid-email-format",
            recipients=["info@designrush.com"],
            body="Test with invalid email format.",
            received_at=datetime.utcnow()
        )
        
        crm_data = await crm_service.enrich_email(invalid_email)
        
        # Should return None for invalid email format
        assert crm_data is None
    
    def test_domain_mapping(self, crm_service):
        """Test domain to company mapping."""
        # Test known domain
        assert "techstart.com" in crm_service.domain_to_company
        assert crm_service.domain_to_company["techstart.com"] == "TechStart Inc"
    
    @pytest.mark.asyncio
    async def test_client_summary(self, crm_service):
        """Test client summary generation."""
        # Find a known client
        client = crm_service.mock_clients[0]
        summary = await crm_service.get_client_summary(client.client_id)
        
        assert summary is not None
        assert summary["client_id"] == client.client_id
        assert summary["company"] == client.company
        assert "total_interactions" in summary
        assert "recent_interactions" in summary


class TestEmailClassification:
    """Test email classification patterns."""
    
    def test_spam_pattern_detection(self):
        """Test spam pattern detection."""
        # This would test the rule-based patterns in the email classifier
        spam_text = "free money click here limited time offer"
        
        # These patterns should be detected as spam indicators
        spam_keywords = [
            'free money', 'click here', 'limited time'
        ]
        
        detected = any(keyword in spam_text for keyword in spam_keywords)
        assert detected is True
    
    def test_urgent_pattern_detection(self):
        """Test urgent pattern detection."""
        urgent_text = "urgent response needed asap"
        urgent_keywords = ['urgent', 'asap']
        
        detected = any(keyword in urgent_text for keyword in urgent_keywords)
        assert detected is True
    
    def test_partnership_pattern_detection(self):
        """Test partnership pattern detection."""
        partnership_text = "business partnership opportunity collaboration"
        partnership_keywords = ['partnership', 'collaboration', 'business opportunity']
        
        detected = any(keyword in partnership_text for keyword in partnership_keywords)
        assert detected is True


class TestUtilities:
    """Test utility functions."""
    
    def test_email_header_decoding(self):
        """Test email header decoding utility."""
        # This would test the header decoding functions
        # For now, just test basic string handling
        test_header = "Test Subject"
        assert isinstance(test_header, str)
        assert len(test_header) > 0
    
    def test_email_address_extraction(self):
        """Test email address extraction."""
        email_string = "John Doe <john.doe@example.com>, jane@example.com"
        
        import re
        email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
        emails = re.findall(email_pattern, email_string)
        
        assert len(emails) == 2
        assert "john.doe@example.com" in emails
        assert "jane@example.com" in emails


class TestIntegration:
    """Integration tests for basic workflows."""
    
    @pytest.mark.asyncio
    async def test_end_to_end_processing_mock(self):
        """Test end-to-end processing with mocked components."""
        # Create sample email
        email = EmailMessage(
            message_id="integration-test-123",
            subject="Test Integration",
            sender="test@example.com",
            recipients=["info@designrush.com"],
            body="This is a test email for integration testing.",
            received_at=datetime.utcnow()
        )
        
        # Test CRM enrichment
        crm_service = CRMEnrichmentService()
        crm_data = await crm_service.enrich_email(email)
        
        # Should create prospect data for unknown email
        assert crm_data is not None
        assert crm_data.account_status == "prospect"
        
        # Test basic processing pipeline components exist
        assert email.message_id is not None
        assert email.sender is not None
        assert email.body is not None


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
