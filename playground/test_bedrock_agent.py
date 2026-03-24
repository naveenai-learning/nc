import boto3
import json
import os

def list_available_foundation_models(region='us-east-1'):
    """List all foundation models available in Bedrock"""
    try:
        bedrock = boto3.client('bedrock', region_name=region)
        
        response = bedrock.list_foundation_models()
        
        print("=" * 80)
        print("AVAILABLE FOUNDATION MODELS IN BEDROCK")
        print("=" * 80)
        
        anthropic_models = []
        for model in response['modelSummaries']:
            if 'anthropic' in model['modelId'].lower():
                anthropic_models.append(model)
                print(f"\n✓ Model ID: {model['modelId']}")
                print(f"  Model Name: {model['modelName']}")
                print(f"  Provider: {model['providerName']}")
                print(f"  Input Modalities: {model.get('inputModalities', [])}")
                print(f"  Output Modalities: {model.get('outputModalities', [])}")
                print(f"  Customizations Supported: {model.get('customizationsSupported', [])}")
                print(f"  Inference Types: {model.get('inferenceTypesSupported', [])}")
        
        return anthropic_models
    except Exception as e:
        print(f"Error listing models: {e}")
        return []

def list_inference_profiles(region='us-east-1'):
    """List all inference profiles (required for on-demand access)"""
    try:
        bedrock = boto3.client('bedrock', region_name=region)
        
        response = bedrock.list_inference_profiles()
        
        print("\n" + "=" * 80)
        print("AVAILABLE INFERENCE PROFILES (Use these for on-demand access)")
        print("=" * 80)
        
        profiles = []
        for profile in response['inferenceProfileSummaries']:
            if 'anthropic' in profile['inferenceProfileId'].lower():
                profiles.append(profile)
                print(f"\n✓ Inference Profile ID: {profile['inferenceProfileId']}")
                print(f"  Profile Name: {profile['inferenceProfileName']}")
                print(f"  Type: {profile['type']}")
                print(f"  Status: {profile['status']}")
                if 'models' in profile:
                    print(f"  Underlying Models: {profile['models']}")
        
        return profiles
    except Exception as e:
        print(f"Error listing inference profiles: {e}")
        return []

def check_model_access(region='us-east-1'):
    """Check which models you have access to"""
    try:
        bedrock = boto3.client('bedrock', region_name=region)
        
        # Get model access status
        print("\n" + "=" * 80)
        print("CHECKING MODEL ACCESS STATUS")
        print("=" * 80)
        
        # Try to get foundation model details
        model_ids = [
            "anthropic.claude-3-5-sonnet-20241022-v2:0",
            "anthropic.claude-3-5-haiku-20241022-v1:0",
            "anthropic.claude-3-opus-20240229-v1:0"
        ]
        
        for model_id in model_ids:
            try:
                response = bedrock.get_foundation_model(modelIdentifier=model_id)
                print(f"\n✓ Access granted to: {model_id}")
            except Exception as e:
                print(f"\n✗ No access to: {model_id}")
                
    except Exception as e:
        print(f"Error checking model access: {e}")

def test_inference_profile(profile_id, region='us-east-1'):
    """Test a specific inference profile"""
    try:
        bedrock_runtime = boto3.client('bedrock-runtime', region_name=region)
        
        print(f"\n" + "=" * 80)
        print(f"TESTING INFERENCE PROFILE: {profile_id}")
        print("=" * 80)
        
        request_body = {
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": 100,
            "messages": [
                {
                    "role": "user",
                    "content": "Say 'Hello! I'm working correctly!' if you can read this."
                }
            ]
        }
        
        response = bedrock_runtime.invoke_model(
            modelId=profile_id,
            body=json.dumps(request_body)
        )
        
        response_body = json.loads(response['body'].read())
        
        print(f"\n✅ SUCCESS! Profile {profile_id} is working!")
        print(f"Response: {response_body['content'][0]['text']}\n")
        return True
        
    except Exception as e:
        print(f"\n❌ FAILED! Error with profile {profile_id}")
        print(f"Error: {str(e)}\n")
        return False

def main():
    # Set your region
    region = os.environ.get('AWS_DEFAULT_REGION', 'us-east-1')
    
    print(f"\nChecking Bedrock setup in region: {region}\n")
    
    # Step 1: List all available foundation models
    models = list_available_foundation_models(region)
    
    # Step 2: List inference profiles
    profiles = list_inference_profiles(region)
    
    # Step 3: Check model access
    check_model_access(region)
    
    # Step 4: Test inference profiles
    if profiles:
        print("\n" + "=" * 80)
        print("TESTING INFERENCE PROFILES")
        print("=" * 80)
        
        for profile in profiles[:3]:  # Test first 3 profiles
            test_inference_profile(profile['inferenceProfileId'], region)
    
    # Step 5: Provide recommendations
    print("\n" + "=" * 80)
    print("RECOMMENDED INFERENCE PROFILE IDS TO USE:")
    print("=" * 80)
    if profiles:
        for profile in profiles:
            print(f"  → {profile['inferenceProfileId']}")
    else:
        print("  No inference profiles found. You may need to enable model access.")

if __name__ == "__main__":
    main()