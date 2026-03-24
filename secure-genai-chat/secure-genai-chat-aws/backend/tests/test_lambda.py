import pytest
import json
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))
from local_server import app

@pytest.fixture
def client():
    app.config['TESTING'] = True
    with app.test_client() as client:
        yield client

def test_health(client):
    response = client.get('/health')
    assert response.status_code == 200

def test_create_conversation(client):
    response = client.post('/api/conversations',
                          json={'title': 'Test'},
                          content_type='application/json')
    assert response.status_code == 201

def test_chat(client):
    conv = client.post('/api/conversations', json={'title': 'Test'}, 
                      content_type='application/json')
    conv_data = json.loads(conv.data)
    
    response = client.post('/api/chat',
                          json={'conversationId': conv_data['conversationId'], 
                               'message': 'Hello'},
                          content_type='application/json')
    assert response.status_code == 200
