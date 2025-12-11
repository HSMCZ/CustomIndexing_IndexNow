# Readme
Python script to crawl sitemap and send it to IndexNow

# Requirements
Python 3.7+
requests library

# Install requests with:
pip install requests

# how to Configure:
INDEXNOW_KEY          # your IndexNow key (file content)
KEY_FILE_URL          # URL of your key file
ROOT_SITEMAP_URL      # root sitemap of your site
SITE_HOST             # domain of your site

# How to use:
1. Install Python
  Make sure you have Python 3.7 or newer installed.
  You can check your version with:
  ```
  python --version
  ```

2. Download the Script
  Save the file as: main.py
  This script automatically installs the required requests library if it is missing.

3. Edit the Configuration
  ```
  INDEXNOW_KEY          # your IndexNow key (file content)
  KEY_FILE_URL          # URL of your key file
  ROOT_SITEMAP_URL      # root sitemap of your site
  SITE_HOST             # domain of your site
  ```

4. Run the script
  ```
  python indexnow_submit.py
  ```
