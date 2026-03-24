#!/bin/bash

echo "Preparing to push to GitHub..."

if [ ! -d .git ]; then
    git init
    git branch -M main
fi

if ! git remote get-url origin > /dev/null 2>&1; then
    echo "Enter your GitHub repository URL:"
    read -p "URL: " repo_url
    git remote add origin "$repo_url"
fi

git add .
git commit -m "Initial commit: Secure GenAI Chat Application"
git push -u origin main

echo "✅ Successfully pushed to GitHub!"
