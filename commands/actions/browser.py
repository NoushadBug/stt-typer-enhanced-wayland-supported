"""Browser control actions."""
import subprocess
import logging
import urllib.parse

logger = logging.getLogger(__name__)

# Browser configuration
BROWSERS = {
    'brave': {
        'binary': 'brave',
        'private_flag': '--incognito',
        'search_urls': {
            'youtube': 'https://www.youtube.com/results?search_query=',
            'google': 'https://www.google.com/search?q=',
            'gemini': 'https://gemini.google.com/?q=',
            'chatgpt': 'https://chatgpt.com/?q='
        }
    },
    'firefox': {
        'binary': 'firefox',
        'private_flag': '--private-window',
        'search_urls': {
            'youtube': 'https://www.youtube.com/results?search_query=',
            'google': 'https://www.google.com/search?q=',
            'gemini': 'https://gemini.google.com/?q=',
            'chatgpt': 'https://chatgpt.com/?q='
        }
    },
    'chromium': {
        'binary': 'chromium',
        'private_flag': '--incognito',
        'search_urls': {
            'youtube': 'https://www.youtube.com/results?search_query=',
            'google': 'https://www.google.com/search?q=',
            'gemini': 'https://gemini.google.com/?q=',
            'chatgpt': 'https://chatgpt.com/?q='
        }
    }
}

DEFAULT_BROWSER = 'brave'


def _detect_browser() -> str:
    """Detect which browser is available."""
    for browser_name, config in BROWSERS.items():
        if subprocess.run(['which', config['binary']], capture_output=True).returncode == 0:
            logger.info(f"Using browser: {browser_name}")
            return browser_name
    logger.warning(f"No browser found, defaulting to {DEFAULT_BROWSER}")
    return DEFAULT_BROWSER


def _get_browser_config(browser_name: str = None) -> dict:
    """Get browser configuration."""
    if not browser_name:
        browser_name = _detect_browser()
    return BROWSERS.get(browser_name, BROWSERS[DEFAULT_BROWSER])


def browser_private(params: dict) -> bool:
    """Open browser in private/incognito mode."""
    config = _get_browser_config()
    try:
        subprocess.Popen([
            config['binary'],
            config['private_flag']
        ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )
        logger.info(f"Opened {config['binary']} in private mode")
        return True
    except Exception as e:
        logger.error(f"Error opening browser: {e}")
        return False


def _search(engine: str, query: str, browser_name: str = None) -> bool:
    """Open browser and search on specified engine."""
    config = _get_browser_config(browser_name)

    if engine not in config['search_urls']:
        logger.error(f"Unknown search engine: {engine}")
        logger.info(f"Available: {', '.join(config['search_urls'].keys())}")
        return False

    # URL encode query
    encoded_query = urllib.parse.quote(query)
    url = config['search_urls'][engine] + encoded_query

    try:
        subprocess.Popen([
            config['binary'],
            url
        ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )
        logger.info(f"Searching {engine} for: {query}")
        return True
    except Exception as e:
        logger.error(f"Error opening search: {e}")
        return False


def browser_search_youtube(params: dict) -> bool:
    """Search YouTube."""
    query = params.get('query', '').strip()
    if not query:
        logger.error("No search query specified")
        return False
    return _search('youtube', query)


def browser_search_google(params: dict) -> bool:
    """Search Google."""
    query = params.get('query', '').strip()
    if not query:
        logger.error("No search query specified")
        return False
    return _search('google', query)


def browser_search_gemini(params: dict) -> bool:
    """Search Gemini."""
    query = params.get('query', '').strip()
    if not query:
        logger.error("No search query specified")
        return False
    return _search('gemini', query)


def browser_search_chatgpt(params: dict) -> bool:
    """Search ChatGPT."""
    query = params.get('query', '').strip()
    if not query:
        logger.error("No search query specified")
        return False
    return _search('chatgpt', query)


def browser_open(params: dict) -> bool:
    """Open specific URL in browser."""
    config = _get_browser_config()
    url = params.get('url', '').strip()

    if not url:
        logger.error("No URL specified")
        return False

    # Add https:// if missing
    if not url.startswith(('http://', 'https://')):
        url = 'https://' + url

    try:
        subprocess.Popen([
            config['binary'],
            url
        ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )
        logger.info(f"Opened URL: {url}")
        return True
    except Exception as e:
        logger.error(f"Error opening URL: {e}")
        return False
