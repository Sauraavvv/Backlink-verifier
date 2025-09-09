import streamlit as st
import requests
from bs4 import BeautifulSoup
import pandas as pd
from urllib.parse import urlparse, urljoin
import time
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
import logging
import random
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class BacklinksVerifier:
    def __init__(self, timeout=10, delay=1):
        self.timeout = timeout
        self.delay = delay
        self.session = requests.Session()
        
        # Rotate user agents to avoid detection
        self.user_agents = [
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:109.0) Gecko/20100101 Firefox/121.0',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.1 Safari/605.1.15'
        ]
        
        # Setup retry strategy
        retry_strategy = Retry(
            total=3,
            backoff_factor=2,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["HEAD", "GET", "OPTIONS"]
        )
        adapter = HTTPAdapter(max_retries=retry_strategy)
        self.session.mount("http://", adapter)
        self.session.mount("https://", adapter)
    
    def normalize_url(self, url):
        """Normalize URL by adding protocol if missing"""
        if not url.startswith(('http://', 'https://')):
            url = 'https://' + url
        return url
    
    def fetch_page_content(self, url, max_retries=3):
        """Fetch and parse page content with enhanced error handling"""
        url = self.normalize_url(url)
        
        for attempt in range(max_retries):
            try:
                # Special handling for known problematic domains
                domain = urlparse(url).netloc.lower()
                
                # Base headers
                headers = {
                    'User-Agent': random.choice(self.user_agents),
                    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8',
                    'Accept-Language': 'en-US,en;q=0.9',
                    'Accept-Encoding': 'gzip, deflate, br',
                    'Connection': 'keep-alive',
                    'Upgrade-Insecure-Requests': '1',
                    'Cache-Control': 'max-age=0',
                    'DNT': '1'
                }
                
                # Add domain-specific headers
                if 'heylink.me' in domain or 'cloudflare' in domain:
                    headers.update({
                        'Sec-Fetch-Dest': 'document',
                        'Sec-Fetch-Mode': 'navigate', 
                        'Sec-Fetch-Site': 'none',
                        'Sec-Fetch-User': '?1',
                        'Sec-CH-UA': '"Not_A Brand";v="8", "Chromium";v="120", "Google Chrome";v="120"',
                        'Sec-CH-UA-Mobile': '?0',
                        'Sec-CH-UA-Platform': '"macOS"',
                        'Referer': 'https://www.google.com/'
                    })
                else:
                    headers.update({
                        'Sec-Fetch-Dest': 'document',
                        'Sec-Fetch-Mode': 'navigate',
                        'Sec-Fetch-Site': 'none'
                    })
                
                # Add random delay and special handling for protected sites
                if attempt > 0:
                    if 'heylink.me' in domain:
                        time.sleep(random.uniform(3, 8))  # Longer delay for protected sites
                    else:
                        time.sleep(random.uniform(2, 5))
                
                # For Cloudflare-protected sites, try to warm up the session first
                if attempt == 0 and ('heylink.me' in domain or 'cloudflare' in domain):
                    try:
                        # Make a quick HEAD request first to establish session
                        self.session.head(url, headers=headers, timeout=5)
                        time.sleep(1)
                    except:
                        pass  # Ignore errors in warmup
                
                response = self.session.get(
                    url, 
                    headers=headers,
                    timeout=self.timeout,
                    allow_redirects=True,
                    verify=True,
                    stream=False
                )
                
                # Handle specific status codes
                if response.status_code == 403:
                    # For 403 errors, try to extract any available content first
                    if response.content:
                        try:
                            response.encoding = response.apparent_encoding or 'utf-8'
                            content_text = response.text.lower()
                            # Sometimes 403 pages still contain the target content
                            if len(content_text) > 100:  # If we got substantial content
                                return {
                                    'success': True,
                                    'text_content': content_text,
                                    'html_content': content_text,
                                    'status_code': 403,
                                    'url': response.url,
                                    'warning': '403 Forbidden but content was accessible'
                                }
                        except:
                            pass
                    
                    if attempt < max_retries - 1:
                        continue
                    return {
                        'success': False,
                        'error': f'403 Forbidden - Access denied (tried {max_retries} times)',
                        'status_code': 403,
                        'url': url
                    }
                
                if response.status_code == 429:
                    if attempt < max_retries - 1:
                        time.sleep(random.uniform(5, 10))  # Longer wait for rate limiting
                        continue
                    return {
                        'success': False,
                        'error': f'429 Too Many Requests - Rate limited (tried {max_retries} times)',
                        'status_code': 429,
                        'url': url
                    }
                
                response.raise_for_status()
                
                # Parse content with better encoding handling
                response.encoding = response.apparent_encoding or 'utf-8'
                soup = BeautifulSoup(response.content, 'html.parser')
                
                # Remove script and style elements for cleaner text
                for script in soup(["script", "style"]):
                    script.decompose()
                
                # Get text content and HTML content
                text_content = soup.get_text(separator=' ', strip=True).lower()
                html_content = str(soup).lower()
                
                return {
                    'success': True,
                    'text_content': text_content,
                    'html_content': html_content,
                    'status_code': response.status_code,
                    'url': response.url
                }
                
            except requests.exceptions.Timeout:
                if attempt < max_retries - 1:
                    continue
                return {
                    'success': False,
                    'error': f'Request timeout after {self.timeout} seconds',
                    'status_code': None,
                    'url': url
                }
            except requests.exceptions.RequestException as e:
                if attempt < max_retries - 1 and '403' not in str(e) and '429' not in str(e):
                    continue
                return {
                    'success': False,
                    'error': str(e),
                    'status_code': getattr(e.response, 'status_code', None) if hasattr(e, 'response') and e.response else None,
                    'url': url
                }
        
        return {
            'success': False,
            'error': f'Failed after {max_retries} attempts',
            'status_code': None,
            'url': url
        }
    
    def verify_backlink(self, url, search_term, search_in_html=True, case_sensitive=False):
        """Verify if search term exists in the page with improved detection"""
        result = self.fetch_page_content(url)
        
        if not result['success']:
            return {
                'url': url,
                'search_term': search_term,
                'verified': False,
                'error': result['error'],
                'status_code': result.get('status_code'),
                'found_in': None,
                'context': None
            }
        
        # Prepare search terms with multiple variations
        if case_sensitive:
            search_variations = [search_term]
        else:
            base_term = search_term.lower()
            search_variations = [
                base_term,
                search_term.upper(),
                search_term.title(),
                base_term.replace('www.', ''),  # Without www
                base_term.replace('https://', '').replace('http://', ''),  # Without protocol
                base_term.replace('https://www.', '').replace('http://www.', ''),  # Without protocol and www
            ]
            
            # Add domain-specific variations
            if '.' in base_term:
                domain_parts = base_term.replace('https://', '').replace('http://', '').replace('www.', '').split('.')
                if len(domain_parts) >= 2:
                    # Add domain without TLD (e.g., "gulbhahar" from "gulbhahar.com")
                    search_variations.append(domain_parts[0])
                    # Add full domain without protocol/www
                    clean_domain = '.'.join(domain_parts)
                    search_variations.append(clean_domain)
            
            # Remove duplicates while preserving order
            search_variations = list(dict.fromkeys(search_variations))
        
        text_content = result['text_content'] if case_sensitive else result['text_content']
        html_content = result['html_content'] if case_sensitive else result['html_content']
        
        found_in_text = False
        found_in_html = False
        context = None
        found_variation = None
        
        # Check each variation in text content
        for variation in search_variations:
            if variation in text_content:
                found_in_text = True
                found_variation = variation
                # Extract context around the found term
                index = text_content.find(variation)
                if index != -1:
                    start = max(0, index - 100)
                    end = min(len(text_content), index + len(variation) + 100)
                    context = text_content[start:end].strip()
                break
        
        # Check in HTML if not found in text and option is enabled
        if not found_in_text and search_in_html:
            for variation in search_variations:
                if variation in html_content:
                    found_in_html = True
                    found_variation = variation
                    context = "Found in HTML source code"
                    break
        
        # Additional checks for URL components and page metadata
        if not found_in_text and not found_in_html:
            # Check if the search term appears in the current URL
            current_url = result.get('url', url).lower()
            for variation in search_variations:
                if variation in current_url:
                    found_in_html = True
                    found_variation = variation
                    context = f"Found in page URL: {current_url}"
                    break
            
            # Check for partial domain matches in URL paths
            if not found_in_html and '.' in search_term:
                domain_base = search_term.replace('https://', '').replace('http://', '').replace('www.', '').split('.')[0].lower()
                if len(domain_base) > 3 and domain_base in current_url:  # Only check meaningful domain parts
                    found_in_html = True
                    found_variation = domain_base
                    context = f"Domain component '{domain_base}' found in URL: {current_url}"
        
        verified = found_in_text or found_in_html
        found_in = "Page Text" if found_in_text else ("HTML Source" if found_in_html else None)
        
        return {
            'url': url,
            'search_term': search_term,
            'verified': verified,
            'error': None,
            'status_code': result['status_code'],
            'found_in': found_in,
            'context': context,
            'found_variation': found_variation,
            'search_variations_tried': search_variations,
            'warning': result.get('warning')
        }
    
    def verify_multiple_backlinks(self, urls, search_term, search_in_html=True, case_sensitive=False, max_workers=3):
        """Verify multiple backlinks concurrently with better rate limiting"""
        results = []
        
        # Reduce max_workers to be more respectful
        max_workers = min(max_workers, 3)
        
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            # Submit all tasks
            future_to_url = {
                executor.submit(self.verify_backlink, url.strip(), search_term, search_in_html, case_sensitive): url.strip() 
                for url in urls if url.strip()
            }
            
            # Collect results as they complete
            for i, future in enumerate(as_completed(future_to_url)):
                try:
                    result = future.result()
                    results.append(result)
                except Exception as e:
                    url = future_to_url[future]
                    results.append({
                        'url': url,
                        'search_term': search_term,
                        'verified': False,
                        'error': f"Processing error: {str(e)}",
                        'status_code': None,
                        'found_in': None,
                        'context': None
                    })
                
                # Progressive delay - longer delays as we process more URLs
                base_delay = self.delay
                progressive_delay = base_delay + (i * 0.1)  # Increase delay slightly for each request
                time.sleep(random.uniform(progressive_delay, progressive_delay + 1))
        
        return results

def main():
    st.set_page_config(
        page_title="Backlinks Verifier",
        page_icon="🔗",
        layout="wide"
    )
    
    st.title("🔗 Backlinks Verifier")
    st.markdown("Verify if your website/keyword appears on specific web pages")
    
    # Sidebar configuration
    st.sidebar.header("Configuration")
    timeout = st.sidebar.slider("Request Timeout (seconds)", 5, 30, 10)
    delay = st.sidebar.slider("Delay between requests (seconds)", 0.5, 5.0, 1.0)
    max_workers = st.sidebar.slider("Max concurrent requests", 1, 10, 3)
    search_in_html = st.sidebar.checkbox("Search in HTML source code", value=True, 
                                        help="Also search in HTML source code, not just visible text")
    
    # Initialize verifier
    verifier = BacklinksVerifier(timeout=timeout, delay=delay)
    
    # Main interface
    col1, col2 = st.columns([1, 1])
    
    with col1:
        st.subheader("URLs to Check")
        urls_input = st.text_area(
            "Enter URLs (one per line)",
            height=200,
            placeholder="https://example1.com\nhttps://example2.com\nwww.example3.com"
        )
        
        # Option to upload CSV file
        uploaded_file = st.file_uploader("Or upload a CSV file with URLs", type=['csv'])
        if uploaded_file:
            try:
                df = pd.read_csv(uploaded_file)
                if 'url' in df.columns:
                    urls_from_file = df['url'].dropna().tolist()
                    st.success(f"Loaded {len(urls_from_file)} URLs from CSV")
                    urls_input = '\n'.join(urls_from_file)
                else:
                    st.error("CSV file must have a 'url' column")
            except Exception as e:
                st.error(f"Error reading CSV: {str(e)}")
    
    with col2:
        st.subheader("Search Configuration")
        search_term = st.text_input(
            "Search Term/Keyword",
            placeholder="www.gulbahar.com",
            help="The term to search for on each page"
        )
        
        case_sensitive = st.checkbox("Case sensitive search", value=False)
        debug_mode = st.checkbox("Debug mode", value=False, help="Show detailed search information")
        
        if st.button("🔍 Verify Backlinks", type="primary", use_container_width=True):
            if not urls_input.strip():
                st.error("Please enter at least one URL to check")
            elif not search_term.strip():
                st.error("Please enter a search term")
            else:
                urls = [url.strip() for url in urls_input.strip().split('\n') if url.strip()]
                
                st.info(f"Checking {len(urls)} URLs for '{search_term}'...")
                
                # Progress bar
                progress_bar = st.progress(0)
                status_text = st.empty()
                
                # Verify backlinks
                with st.spinner("Verifying backlinks..."):
                    results = verifier.verify_multiple_backlinks(
                        urls, search_term, search_in_html, case_sensitive, max_workers
                    )
                
                # Add debug information if enabled
                if debug_mode:
                    for result in results:
                        if 'search_variations_tried' in result:
                            result['debug_info'] = f"Searched for: {', '.join(result['search_variations_tried'][:5])}{'...' if len(result['search_variations_tried']) > 5 else ''}"
                
                progress_bar.progress(100)
                status_text.text("Verification completed!")
                
                # Display results
                st.subheader("Results")
                
                # Enhanced summary with error breakdown
                verified_count = sum(1 for r in results if r['verified'])
                error_count = sum(1 for r in results if r.get('error'))
                total_count = len(results)
                
                col1, col2, col3, col4 = st.columns(4)
                with col1:
                    st.metric("Total URLs", total_count)
                with col2:
                    st.metric("Verified ✅", verified_count)
                with col3:
                    st.metric("Errors ❌", error_count)
                with col4:
                    st.metric("Success Rate", f"{(verified_count/total_count)*100:.1f}%")
                
                # Error breakdown
                if error_count > 0:
                    error_categories = {}
                    for result in results:
                        if result.get('error'):
                            category = result.get('error_category', 'Unknown')
                            error_categories[category] = error_categories.get(category, 0) + 1
                    
                    with st.expander(f"Error Breakdown ({error_count} errors)"):
                        for category, count in sorted(error_categories.items(), key=lambda x: x[1], reverse=True):
                            st.write(f"**{category}**: {count} occurrences")
                
                # Detailed results
                df_results = pd.DataFrame(results)
                
                # Color code the results
                def color_verified(val):
                    if val is True:
                        return 'background-color: #d4edda; color: #155724'
                    elif val is False:
                        return 'background-color: #f8d7da; color: #721c24'
                    return ''
                
                # Display with better column order
                display_columns = ['url', 'verified', 'found_in', 'error_category', 'status_code']
                display_df = df_results[display_columns] if all(col in df_results.columns for col in display_columns) else df_results
                
                # Display as styled dataframe
                styled_df = display_df.style.applymap(color_verified, subset=['verified'])
                st.dataframe(styled_df, use_container_width=True)
                
                # Export options
                st.subheader("Export Results")
                col1, col2 = st.columns(2)
                
                with col1:
                    csv = df_results.to_csv(index=False)
                    st.download_button(
                        "Download as CSV",
                        csv,
                        f"backlinks_verification_{int(time.time())}.csv",
                        "text/csv"
                    )
                
                with col2:
                    # Show only verified results
                    verified_df = df_results[df_results['verified'] == True]
                    if not verified_df.empty:
                        verified_csv = verified_df.to_csv(index=False)
                        st.download_button(
                            "Download Verified Only",
                            verified_csv,
                            f"verified_backlinks_{int(time.time())}.csv",
                            "text/csv"
                        )
                
                # Detailed view for verified links
                if verified_count > 0:
                    with st.expander(f"View Details for Verified Links ({verified_count})"):
                        for result in results:
                            if result['verified']:
                                st.write(f"**URL:** {result['url']}")
                                st.write(f"**Found in:** {result['found_in']}")
                                if result.get('found_variation'):
                                    st.write(f"**Matched term:** {result['found_variation']}")
                                if result['context']:
                                    st.write(f"**Context:** ...{result['context'][:200]}...")
                                if debug_mode and result.get('debug_info'):
                                    st.write(f"**Debug:** {result['debug_info']}")
                                st.write("---")
                
                # Debug view for failed links
                if debug_mode and error_count > 0:
                    with st.expander(f"Debug Info for Failed Links ({error_count})"):
                        for result in results:
                            if not result['verified'] and not result.get('error'):
                                st.write(f"**URL:** {result['url']}")
                                if result.get('debug_info'):
                                    st.write(f"**Debug:** {result['debug_info']}")
                                st.write(f"**Status:** {result.get('status_code', 'Unknown')}")
                                st.write("---")

if __name__ == "__main__":
    main()