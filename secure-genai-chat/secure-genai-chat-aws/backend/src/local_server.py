from flask import Flask, request, jsonify
from flask_cors import CORS
import os
import json
import uuid
from datetime import datetime
import boto3
from botocore.config import Config
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)
CORS(app)

USE_MOCK_BEDROCK = os.environ.get('USE_MOCK_BEDROCK', 'true').lower() == 'true'
DYNAMODB_ENDPOINT = os.environ.get('DYNAMODB_ENDPOINT', 'http://localhost:8000')

dynamodb = boto3.resource(
    'dynamodb',
    endpoint_url=DYNAMODB_ENDPOINT,
    aws_access_key_id='test',
    aws_secret_access_key='test',
    region_name='us-east-1',
    config=Config(signature_version='v4')
)

CONVERSATIONS_TABLE = 'local-conversations'
MESSAGES_TABLE = 'local-messages'

mock_data = {'conversations': {}, 'messages': {}}

def init_tables():
    try:
        for table_name, key_schema in [
            (CONVERSATIONS_TABLE, [{'AttributeName': 'userId', 'KeyType': 'HASH'},
                                   {'AttributeName': 'conversationId', 'KeyType': 'RANGE'}]),
            (MESSAGES_TABLE, [{'AttributeName': 'conversationId', 'KeyType': 'HASH'},
                             {'AttributeName': 'messageId', 'KeyType': 'RANGE'}])
        ]:
            try:
                attrs = [{'AttributeName': k['AttributeName'], 'AttributeType': 'S'} 
                        for k in key_schema]
                dynamodb.create_table(
                    TableName=table_name,
                    KeySchema=key_schema,
                    AttributeDefinitions=attrs,
                    BillingMode='PAY_PER_REQUEST'
                )
                logger.info(f"Created: {table_name}")
            except Exception as e:
                if 'ResourceInUseException' not in str(e):
                    logger.warning(f"Table error: {e}")
    except Exception as e:
        logger.error(f"Init error: {e}")

def generate_ai_response(message, history):
    responses = {
        'hello': 'Hello! I\'m in local dev mode.',
        'hi': 'Hi there! This is local development.',
        'test': 'Test successful!',
    }
    msg_lower = message.lower()
    for key, resp in responses.items():
        if key in msg_lower:
            return resp
    return f'I received: "{message}". Mock response from local dev.'

@app.route('/health', methods=['GET'])
def health():
    return jsonify({'status': 'healthy', 'environment': 'local'}), 200

@app.route('/api/conversations', methods=['GET'])
def get_conversations():
    try:
        table = dynamodb.Table(CONVERSATIONS_TABLE)
        response = table.query(
            KeyConditionExpression='userId = :uid',
            ExpressionAttributeValues={':uid': 'test-user-123'}
        )
        return jsonify({'conversations': response.get('Items', [])}), 200
    except:
        return jsonify({'conversations': list(mock_data['conversations'].values())}), 200

@app.route('/api/conversations', methods=['POST'])
def create_conversation():
    data = request.get_json()
    conv_id = str(uuid.uuid4())
    timestamp = int(datetime.utcnow().timestamp() * 1000)
    
    conversation = {
        'userId': 'test-user-123',
        'conversationId': conv_id,
        'title': data.get('title', 'New Conversation'),
        'createdAt': timestamp,
        'updatedAt': timestamp,
        'messageCount': 0
    }
    
    try:
        table = dynamodb.Table(CONVERSATIONS_TABLE)
        table.put_item(Item=conversation)
    except:
        mock_data['conversations'][conv_id] = conversation
    
    return jsonify(conversation), 201

@app.route('/api/conversations/<conversation_id>', methods=['GET'])
def get_conversation(conversation_id):
    try:
        conv_table = dynamodb.Table(CONVERSATIONS_TABLE)
        conv = conv_table.get_item(
            Key={'userId': 'test-user-123', 'conversationId': conversation_id}
        ).get('Item')
        
        msg_table = dynamodb.Table(MESSAGES_TABLE)
        msgs = msg_table.query(
            KeyConditionExpression='conversationId = :cid',
            ExpressionAttributeValues={':cid': conversation_id}
        ).get('Items', [])
        
        if not conv:
            return jsonify({'error': 'Not found'}), 404
        
        return jsonify({
            'conversation': conv,
            'messages': sorted(msgs, key=lambda x: x.get('timestamp', 0))
        }), 200
    except:
        conv = mock_data['conversations'].get(conversation_id)
        msgs = [m for m in mock_data['messages'].values() 
               if m.get('conversationId') == conversation_id]
        if not conv:
            return jsonify({'error': 'Not found'}), 404
        return jsonify({'conversation': conv, 'messages': msgs}), 200

@app.route('/api/chat', methods=['POST'])
def chat():
    data = request.get_json()
    conv_id = data.get('conversationId')
    user_msg = data.get('message', '')
    
    if not conv_id or not user_msg:
        return jsonify({'error': 'Missing fields'}), 400
    
    timestamp = int(datetime.utcnow().timestamp() * 1000)
    ai_resp = generate_ai_response(user_msg, [])
    
    user_msg_obj = {
        'conversationId': conv_id,
        'messageId': str(uuid.uuid4()),
        'role': 'user',
        'content': user_msg,
        'timestamp': timestamp
    }
    
    ai_msg_obj = {
        'conversationId': conv_id,
        'messageId': str(uuid.uuid4()),
        'role': 'assistant',
        'content': ai_resp,
        'timestamp': timestamp + 1
    }
    
    try:
        msg_table = dynamodb.Table(MESSAGES_TABLE)
        msg_table.put_item(Item=user_msg_obj)
        msg_table.put_item(Item=ai_msg_obj)
    except:
        mock_data['messages'][user_msg_obj['messageId']] = user_msg_obj
        mock_data['messages'][ai_msg_obj['messageId']] = ai_msg_obj
    
    return jsonify({'userMessage': user_msg_obj, 'aiMessage': ai_msg_obj}), 200

@app.route('/api/conversations/<conversation_id>', methods=['DELETE'])
def delete_conversation(conversation_id):
    try:
        msg_table = dynamodb.Table(MESSAGES_TABLE)
        msgs = msg_table.query(
            KeyConditionExpression='conversationId = :cid',
            ExpressionAttributeValues={':cid': conversation_id}
        ).get('Items', [])
        
        for msg in msgs:
            msg_table.delete_item(
                Key={'conversationId': conversation_id, 'messageId': msg['messageId']}
            )
        
        conv_table = dynamodb.Table(CONVERSATIONS_TABLE)
        conv_table.delete_item(
            Key={'userId': 'test-user-123', 'conversationId': conversation_id}
        )
    except:
        mock_data['conversations'].pop(conversation_id, None)
        mock_data['messages'] = {k: v for k, v in mock_data['messages'].items() 
                                if v.get('conversationId') != conversation_id}
    
    return jsonify({'success': True}), 200

if __name__ == '__main__':
    logger.info("Starting local server...")
    init_tables()
    app.run(host='0.0.0.0', port=3001, debug=True)
