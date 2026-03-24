#!/bin/bash
set -e

echo "🔧 Setting up development environment..."

# Install root dependencies
npm install

# Setup backend
cd backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements-dev.txt
cd ..

# Setup frontend
cd frontend
npm install
cd ..

echo ""
echo "✅ Setup complete!"
echo "Run: npm run docker:up"
