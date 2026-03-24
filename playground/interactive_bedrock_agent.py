import boto3
import json
import os

class ClaudeBedrock:
    def __init__(self, region='ap-southeast-2'):
        self.client = boto3.client(
            service_name='bedrock-runtime',
            region_name=region
        )
        
        # Your available models
        self.models = {
            'sonnet-4': 'apac.anthropic.claude-sonnet-4-20250514-v1:0',
            'sonnet-4.5': 'global.anthropic.claude-sonnet-4-5-20250929-v1:0',  # BEST
            'haiku-4.5': 'global.anthropic.claude-haiku-4-5-20251001-v1:0',     # FASTEST
            'opus-4.5': 'global.anthropic.claude-opus-4-5-20251101-v1:0'        # MOST CAPABLE
        }
        
        self.current_model = self.models['sonnet-4.5']  # Default
    
    def set_model(self, model_name):
        """Switch between models"""
        if model_name in self.models:
            self.current_model = self.models[model_name]
            print(f"✓ Switched to {model_name}: {self.current_model}")
        else:
            print(f"❌ Model {model_name} not found. Available: {list(self.models.keys())}")
    
    def chat(self, prompt, max_tokens=2000, temperature=0.7):
        """Send a message to Claude"""
        try:
            request_body = {
                "anthropic_version": "bedrock-2023-05-31",
                "max_tokens": max_tokens,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": temperature
            }
            
            response = self.client.invoke_model(
                modelId=self.current_model,
                body=json.dumps(request_body)
            )
            
            response_body = json.loads(response['body'].read())
            return response_body['content'][0]['text']
            
        except Exception as e:
            return f"❌ Error: {str(e)}"
    
    def stream_chat(self, prompt, max_tokens=2000):
        """Stream response from Claude"""
        try:
            request_body = {
                "anthropic_version": "bedrock-2023-05-31",
                "max_tokens": max_tokens,
                "messages": [{"role": "user", "content": prompt}]
            }
            
            response = self.client.invoke_model_with_response_stream(
                modelId=self.current_model,
                body=json.dumps(request_body)
            )
            
            print("Claude: ", end="", flush=True)
            full_response = ""
            
            for event in response['body']:
                chunk = json.loads(event['chunk']['bytes'])
                
                if chunk['type'] == 'content_block_delta':
                    text = chunk['delta'].get('text', '')
                    print(text, end="", flush=True)
                    full_response += text
            
            print("\n")
            return full_response
            
        except Exception as e:
            return f"❌ Error: {str(e)}"

# Example usage
if __name__ == "__main__":
    # Initialize
    claude = ClaudeBedrock()
    
    print("🤖 Claude Bedrock Chat\n")
    print("Available models:")
    for name, profile in claude.models.items():
        print(f"  - {name}")
    print()
    
    # Simple chat
    print("=" * 80)
    response = claude.chat("Explain AWS Bedrock in 2 sentences.")
    print(f"Claude: {response}")
    print("=" * 80)
    
    # Streaming chat
    print("\n" + "=" * 80)
    print("Streaming example:")
    claude.stream_chat("Write a haiku about cloud computing.")
    print("=" * 80)
    
    # Switch models
    print("\nTrying fastest model (Haiku):")
    claude.set_model('haiku-4.5')
    response = claude.chat("Count to 5 quickly.")
    print(f"Claude: {response}")