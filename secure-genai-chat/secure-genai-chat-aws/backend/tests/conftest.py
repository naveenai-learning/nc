import pytest
import os

@pytest.fixture(autouse=True)
def setup_env():
    os.environ['USE_MOCK_BEDROCK'] = 'true'
    os.environ['DYNAMODB_ENDPOINT'] = 'http://localhost:8000'
    yield
