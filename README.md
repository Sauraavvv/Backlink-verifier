# 🔗 Backlinks Verifier

A powerful web application to verify if your website or keywords appear on specific web pages. Built with Streamlit and designed to handle various website protection mechanisms.

## Features

- ✅ **Smart Keyword Detection** - Multiple search variations and domain extraction
- 🛡️ **Anti-Bot Protection Bypass** - Handles Cloudflare and other protection systems
- 🔄 **Retry Logic** - Automatic retries with exponential backoff
- 📊 **Detailed Results** - Context, status codes, and debug information
- 📁 **CSV Support** - Upload URLs via CSV and export results
- 🎯 **URL Component Matching** - Finds keywords in URLs even when content is blocked

## Usage

1. Enter URLs to check (one per line)
2. Enter your search term/keyword
3. Configure settings in the sidebar
4. Click "Verify Backlinks"
5. Download results as CSV

## Deployment

This app is deployed on Streamlit Cloud and ready to use!

## Local Development

```bash
pip install -r requirements.txt
streamlit run main.py
```