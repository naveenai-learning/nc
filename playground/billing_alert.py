#!/usr/bin/env python3
"""
AWS Billing Protection Setup Script
Automatically configures billing alarms and service protection
"""

import boto3
import argparse
import sys
from botocore.exceptions import ClientError

class BillingProtectionSetup:
    def __init__(self, email, region='ap-southeast-4'):
        """
        Initialize AWS clients
        Note: Billing metrics are only available in ap-southeast-4
        """
        self.email = email
        self.region = region
        
        # Billing alarms MUST be in ap-southeast-4
        self.cloudwatch = boto3.client('cloudwatch', region_name='ap-southeast-4')
        self.sns = boto3.client('sns', region_name='ap-southeast-4')
        self.iam = boto3.client('iam', region_name=region)
        self.lambda_client = boto3.client('lambda', region_name=region)
        self.budgets = boto3.client('budgets', region_name='ap-southeast-4')
        
    def create_sns_topics(self):
        """Create SNS topics for alerts"""
        print("📧 Creating SNS topics...")
        
        topics = {}
        
        try:
            # Alert topic ($1)
            response = self.sns.create_topic(Name='BillingAlerts')
            topics['alert'] = response['TopicArn']
            print(f"  ✓ Created alert topic: {topics['alert']}")
            
            # Subscribe email
            self.sns.subscribe(
                TopicArn=topics['alert'],
                Protocol='email',
                Endpoint=self.email
            )
            print(f"  ✓ Subscribed {self.email} to alerts")
            
            # Critical topic ($10)
            response = self.sns.create_topic(Name='CriticalBillingAlerts')
            topics['critical'] = response['TopicArn']
            print(f"  ✓ Created critical topic: {topics['critical']}")
            
            # Subscribe email
            self.sns.subscribe(
                TopicArn=topics['critical'],
                Protocol='email',
                Endpoint=self.email
            )
            print(f"  ✓ Subscribed {self.email} to critical alerts")
            
            print("\n  ⚠️  CHECK YOUR EMAIL and confirm both SNS subscriptions!\n")
            
            return topics
            
        except ClientError as e:
            print(f"  ✗ Error creating SNS topics: {e}")
            return None
    
    def create_billing_alarms(self, sns_topics):
        """Create CloudWatch billing alarms"""
        print("⏰ Creating billing alarms...")
        
        try:
            # $1 AUD Alert (~$0.70 USD)
            self.cloudwatch.put_metric_alarm(
                AlarmName='Billing-Alert-1-AUD',
                AlarmDescription='Alert when charges exceed $1 AUD (~$0.70 USD)',
                ActionsEnabled=True,
                AlarmActions=[sns_topics['alert']],
                MetricName='EstimatedCharges',
                Namespace='AWS/Billing',
                Statistic='Maximum',
                Dimensions=[
                    {'Name': 'Currency', 'Value': 'USD'}
                ],
                Period=21600,  # 6 hours
                EvaluationPeriods=1,
                Threshold=0.70,  # ~1 AUD
                ComparisonOperator='GreaterThanThreshold',
                TreatMissingData='notBreaching'
            )
            print("  ✓ Created $1 AUD alert alarm")
            
            # $10 AUD Stop Services (~$7 USD)
            self.cloudwatch.put_metric_alarm(
                AlarmName='Billing-Stop-Services-10-AUD',
                AlarmDescription='CRITICAL - Stop services when charges exceed $10 AUD (~$7 USD)',
                ActionsEnabled=True,
                AlarmActions=[sns_topics['critical']],
                MetricName='EstimatedCharges',
                Namespace='AWS/Billing',
                Statistic='Maximum',
                Dimensions=[
                    {'Name': 'Currency', 'Value': 'USD'}
                ],
                Period=21600,  # 6 hours
                EvaluationPeriods=1,
                Threshold=7.00,  # ~10 AUD
                ComparisonOperator='GreaterThanThreshold',
                TreatMissingData='notBreaching'
            )
            print("  ✓ Created $10 AUD service stop alarm")
            
            return True
            
        except ClientError as e:
            print(f"  ✗ Error creating alarms: {e}")
            return False
    
    def create_lambda_role(self):
        """Create IAM role for Lambda service stopper"""
        print("🔐 Creating IAM role for Lambda...")
        
        assume_role_policy = {
            "Version": "2012-10-17",
            "Statement": [
                {
                    "Effect": "Allow",
                    "Principal": {"Service": "lambda.amazonaws.com"},
                    "Action": "sts:AssumeRole"
                }
            ]
        }
        
        policy_document = {
            "Version": "2012-10-17",
            "Statement": [
                {
                    "Effect": "Allow",
                    "Action": [
                        "logs:CreateLogGroup",
                        "logs:CreateLogStream",
                        "logs:PutLogEvents"
                    ],
                    "Resource": "arn:aws:logs:*:*:*"
                },
                {
                    "Effect": "Allow",
                    "Action": [
                        "ec2:DescribeInstances",
                        "ec2:StopInstances",
                        "rds:DescribeDBInstances",
                        "rds:StopDBInstance",
                        "sagemaker:ListNotebookInstances",
                        "sagemaker:StopNotebookInstance",
                        "sns:Publish"
                    ],
                    "Resource": "*"
                }
            ]
        }
        
        try:
            # Create role
            response = self.iam.create_role(
                RoleName='BillingProtectionLambdaRole',
                AssumeRolePolicyDocument=str(assume_role_policy).replace("'", '"'),
                Description='Role for billing protection Lambda function'
            )
            role_arn = response['Role']['Arn']
            print(f"  ✓ Created IAM role: {role_arn}")
            
            # Attach inline policy
            self.iam.put_role_policy(
                RoleName='BillingProtectionLambdaRole',
                PolicyName='ServiceStopperPolicy',
                PolicyDocument=str(policy_document).replace("'", '"')
            )
            print("  ✓ Attached service stopper policy")
            
            return role_arn
            
        except ClientError as e:
            if e.response['Error']['Code'] == 'EntityAlreadyExists':
                print("  ℹ️  Role already exists, using existing role")
                response = self.iam.get_role(RoleName='BillingProtectionLambdaRole')
                return response['Role']['Arn']
            else:
                print(f"  ✗ Error creating role: {e}")
                return None
    
    def create_service_stopper_lambda(self, role_arn, sns_topic_arn):
        """Create Lambda function to stop services"""
        print("⚡ Creating Lambda service stopper...")
        
        lambda_code = '''
import boto3
import os
import json
from datetime import datetime

def lambda_handler(event, context):
    """Stop all AWS services when billing threshold exceeded"""
    
    sns_client = boto3.client('sns')
    sns_topic = os.environ['SNS_TOPIC_ARN']
    
    stopped_services = []
    errors = []
    
    try:
        # Stop EC2 instances
        ec2 = boto3.client('ec2')
        instances = ec2.describe_instances(
            Filters=[{'Name': 'instance-state-name', 'Values': ['running']}]
        )
        
        instance_ids = []
        for reservation in instances['Reservations']:
            for instance in reservation['Instances']:
                instance_ids.append(instance['InstanceId'])
        
        if instance_ids:
            ec2.stop_instances(InstanceIds=instance_ids)
            stopped_services.append(f"Stopped {len(instance_ids)} EC2 instances")
        
    except Exception as e:
        errors.append(f"EC2 Error: {str(e)}")
    
    try:
        # Stop RDS instances
        rds = boto3.client('rds')
        db_instances = rds.describe_db_instances()
        
        for db in db_instances['DBInstances']:
            if db['DBInstanceStatus'] == 'available':
                db_id = db['DBInstanceIdentifier']
                rds.stop_db_instance(DBInstanceIdentifier=db_id)
                stopped_services.append(f"Stopped RDS: {db_id}")
        
    except Exception as e:
        errors.append(f"RDS Error: {str(e)}")
    
    # Send notification
    message = f"""
🚨 CRITICAL BILLING ALERT - SERVICES STOPPED 🚨

Time: {datetime.now().isoformat()}
Reason: Billing threshold exceeded ($10 AUD)

Actions Taken:
{chr(10).join(['✓ ' + s for s in stopped_services]) if stopped_services else '⚠ No services to stop'}

Errors:
{chr(10).join(['✗ ' + e for e in errors]) if errors else 'None'}

Check AWS Console for details.
    """
    
    sns_client.publish(
        TopicArn=sns_topic,
        Subject='🚨 AWS Services Stopped - Billing Limit',
        Message=message
    )
    
    return {
        'statusCode': 200,
        'body': json.dumps({'stopped': stopped_services, 'errors': errors})
    }
'''
        
        try:
            import zipfile
            import tempfile
            
            # Create zip file with Lambda code
            with tempfile.NamedTemporaryFile(suffix='.zip', delete=False) as tmp:
                with zipfile.ZipFile(tmp.name, 'w') as zf:
                    zf.writestr('lambda_function.py', lambda_code)
                
                with open(tmp.name, 'rb') as f:
                    zip_content = f.read()
            
            # Create Lambda function
            response = self.lambda_client.create_function(
                FunctionName='BillingProtectionServiceStopper',
                Runtime='python3.12',
                Role=role_arn,
                Handler='lambda_function.lambda_handler',
                Code={'ZipFile': zip_content},
                Timeout=300,
                Environment={
                    'Variables': {
                        'SNS_TOPIC_ARN': sns_topic_arn
                    }
                }
            )
            
            print(f"  ✓ Created Lambda function: {response['FunctionArn']}")
            return response['FunctionArn']
            
        except ClientError as e:
            if e.response['Error']['Code'] == 'ResourceConflictException':
                print("  ℹ️  Lambda function already exists")
                response = self.lambda_client.get_function(
                    FunctionName='BillingProtectionServiceStopper'
                )
                return response['Configuration']['FunctionArn']
            else:
                print(f"  ✗ Error creating Lambda: {e}")
                return None
    
    def setup_all(self):
        """Run complete setup"""
        print("=" * 80)
        print("🛡️  AWS BILLING PROTECTION SETUP")
        print("=" * 80)
        print(f"Email: {self.email}")
        print(f"Region: {self.region}\n")
        
        # Step 1: Create SNS topics
        sns_topics = self.create_sns_topics()
        if not sns_topics:
            print("\n❌ Failed to create SNS topics. Aborting.")
            return False
        
        # Step 2: Create billing alarms
        if not self.create_billing_alarms(sns_topics):
            print("\n❌ Failed to create billing alarms.")
            return False
        
        # Step 3: Create IAM role
        role_arn = self.create_lambda_role()
        if not role_arn:
            print("\n❌ Failed to create IAM role.")
            return False
        
        # Wait for role to propagate
        print("\n⏳ Waiting 10 seconds for IAM role to propagate...")
        import time
        time.sleep(10)
        
        # Step 4: Create Lambda function
        lambda_arn = self.create_service_stopper_lambda(
            role_arn, 
            sns_topics['critical']
        )
        if not lambda_arn:
            print("\n❌ Failed to create Lambda function.")
            return False
        
        print("\n" + "=" * 80)
        print("✅ SETUP COMPLETE!")
        print("=" * 80)
        print("\nNext Steps:")
        print("1. ✉️  Check your email and CONFIRM both SNS subscriptions")
        print("2. 🧪 Test the alarms using the test script")
        print("3. 📊 Enable billing alerts in AWS Console:")
        print("   - Go to Billing Dashboard")
        print("   - Billing Preferences")
        print("   - Enable 'Receive Billing Alerts'")
        print("\n⚠️  Important: Billing metrics can take 6-8 hours to appear!")
        
        return True

def main():
    parser = argparse.ArgumentParser(
        description='Set up AWS billing protection with automatic service shutdown'
    )
    parser.add_argument(
        '--email',
        required=True,
        help='Email address for billing alerts'
    )
    parser.add_argument(
        '--region',
        default='ap-southeast-2',
        help='AWS region (default: ap-southeast-2)'
    )
    
    args = parser.parse_args()
    
    try:
        setup = BillingProtectionSetup(args.email, args.region)
        success = setup.setup_all()
        sys.exit(0 if success else 1)
        
    except Exception as e:
        print(f"\n❌ Unexpected error: {e}")
        sys.exit(1)

if __name__ == '__main__':
    main()