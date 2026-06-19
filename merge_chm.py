# merge_chm.py
import re
import os
import urllib.parse
import sys
import subprocess

# Base directories
base_dir = r"C:\work\03_Other\chm2pdf\extracted"
hhc_path = os.path.join(base_dir, "_Temp.hhc")
output_html_path = os.path.join(base_dir, "merged.html")
merged_css_path = os.path.join(base_dir, "merged_style.css")
output_pdf_path = r"C:\work\03_Other\chm2pdf\CANoeCANalyzer.pdf"
msedge_path = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"

if not os.path.exists(hhc_path):
    print("Error: HHC file not found!")
    sys.exit(1)

print("1. Parsing Table of Contents (_Temp.hhc)...")
with open(hhc_path, "r", encoding="utf-8", errors="ignore") as f:
    hhc_content = f.read()

# Match local paths
pattern = re.compile(r'<param\s+name="Local"\s+value="([^"]+)"', re.IGNORECASE)
matches = pattern.findall(hhc_content)

unique_files = []
seen = set()

for file in matches:
    clean_file = file.split('#')[0].split('?')[0]
    clean_file = urllib.parse.unquote(clean_file)
    clean_file = os.path.normpath(clean_file).replace("\\", "/")
    
    if clean_file and clean_file not in seen:
        seen.add(clean_file)
        unique_files.append(clean_file)

unique_files_set = set(unique_files)
print(f"Total entries in HHC: {len(matches)}")
print(f"Unique files to merge: {len(unique_files)}")

# Check file existence
existing_files = []
for file in unique_files:
    full_path = os.path.normpath(os.path.join(base_dir, file))
    if os.path.exists(full_path):
        existing_files.append(file)
    else:
        # Case insensitivity fallback
        dir_name = os.path.dirname(full_path)
        base_name = os.path.basename(full_path).lower()
        found = False
        if os.path.exists(dir_name):
            for f in os.listdir(dir_name):
                if f.lower() == base_name:
                    existing_files.append(os.path.normpath(os.path.join(os.path.dirname(file), f)).replace("\\", "/"))
                    found = True
                    break

print(f"Verified files that exist: {len(existing_files)} / {len(unique_files)}")

# 2. Collect stylesheets
print("2. Scanning files for stylesheets...")
stylesheets_set = set()

for file in existing_files:
    full_path = os.path.join(base_dir, file)
    try:
        with open(full_path, "r", encoding="cp1252", errors="ignore") as f:
            content = f.read()
    except Exception:
        continue
        
    links = re.findall(r'<link\b[^>]*>', content, re.IGNORECASE)
    for link in links:
        if re.search(r'\brel=(?:"stylesheet"|\'stylesheet\')', link, re.IGNORECASE):
            href_match = re.search(r'\bhref=(?:"([^"]*)"|\'([^\']*)\')', link, re.IGNORECASE)
            if href_match:
                href = href_match.group(1) or href_match.group(2) or ""
                current_dir = os.path.dirname(file)
                joined = os.path.join(current_dir, href)
                normalized = os.path.normpath(joined).replace("\\", "/")
                stylesheets_set.add(normalized)

stylesheets = sorted(list(stylesheets_set))
print(f"Found {len(stylesheets)} unique stylesheets.")

# Helper to adjust URL paths in CSS
def adjust_css_urls(css_content, css_file_path):
    def repl_url(match):
        url_path = match.group(1) or match.group(2) or match.group(3) or ""
        url_path = url_path.strip()
        
        # Keep absolute, protocol-based or data URIs unchanged
        if url_path.startswith(("http://", "https://", "data:", "/")) or url_path.startswith("#"):
            return match.group(0)
            
        css_dir = os.path.dirname(css_file_path)
        joined = os.path.join(css_dir, url_path)
        normalized = os.path.normpath(joined).replace("\\", "/")
        return f"url('{normalized}')"

    # Regex for url('...') or url("...") or url(...)
    pattern = r'url\(\s*(?:\'([^\']*)\'|"([^"]*)"|([^\)]*))\s*\)'
    return re.sub(pattern, repl_url, css_content, flags=re.IGNORECASE)

# Merge all CSS contents into a single file with url paths adjusted
print("3. Compiling all CSS into a single merged_style.css...")
merged_css_content = ""
for css in stylesheets:
    full_css_path = os.path.join(base_dir, css)
    if os.path.exists(full_css_path):
        with open(full_css_path, "r", encoding="utf-8", errors="ignore") as f:
            css_data = f.read()
        adjusted_data = adjust_css_urls(css_data, css)
        merged_css_content += f"\n/* --- START OF {css} --- */\n"
        merged_css_content += adjusted_data + "\n"

with open(merged_css_path, "w", encoding="utf-8") as f:
    f.write(merged_css_content)
print(f"Successfully compiled CSS into {merged_css_path}")


# 4. Helper functions for parsing and HTML link rewriting
def resolve_path(current_page_path, rel_path):
    if "#" in rel_path:
        rel_path, anchor = rel_path.split("#", 1)
    else:
        anchor = ""
        
    if "?" in rel_path:
        rel_path, _ = rel_path.split("?", 1)
        
    rel_path = urllib.parse.unquote(rel_path).strip()
    
    if not rel_path:
        return None, anchor
        
    if rel_path.startswith(("http://", "https://", "mailto:", "javascript:")) or rel_path.startswith("#"):
        return None, anchor
        
    current_dir = os.path.dirname(current_page_path)
    joined = os.path.join(current_dir, rel_path)
    normalized = os.path.normpath(joined).replace("\\", "/")
    return normalized, anchor

def get_page_id(page_path):
    normalized = page_path.lower().replace("\\", "/").strip("/")
    safe_id = re.sub(r'[^a-z0-9_-]', '_', normalized)
    return f"page_{safe_id}"


# 5. Generate merged HTML
print("4. Merging all HTML pages into a single merged.html...")
with open(output_html_path, "w", encoding="utf-8") as out:
    # Write HTML head referencing only the compiled stylesheet
    out.write('<!DOCTYPE html>\n<html>\n<head>\n')
    out.write('    <meta charset="utf-8">\n')
    out.write('    <title>CANoe / CANalyzer Help</title>\n')
    out.write('    <link rel="stylesheet" href="merged_style.css">\n')
    
    # Write print-specific and general styling overrides
    out.write('''    <style>
        body {
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
            margin: 0;
            padding: 40px;
            background-color: #ffffff;
            color: #333333;
            line-height: 1.5;
        }
        .chm-page {
            margin-bottom: 60px;
            padding-bottom: 40px;
            border-bottom: 2px solid #eaeaea;
            position: relative;
        }
        @media print {
            body {
                padding: 0;
            }
            .chm-page {
                page-break-after: always;
                border-bottom: none;
                margin-bottom: 0;
                padding-bottom: 0;
            }
        }
        /* Hide typical interactive widgets that fail in print */
        iframe, .MCTopicToolbar_0, #mctoolbar_1250046588_0 {
            display: none !important;
        }
    </style>\n''')
    out.write('</head>\n<body>\n')
    
    # Merge page contents
    processed_count = 0
    for file in existing_files:
        processed_count += 1
        if processed_count % 500 == 0:
            print(f"  Merged {processed_count} / {len(existing_files)} files...")
            
        full_path = os.path.join(base_dir, file)
        try:
            with open(full_path, "r", encoding="cp1252", errors="ignore") as f:
                content = f.read()
        except Exception as e:
            print(f"Error reading {file}: {e}")
            continue
            
        # Extract body
        body_match = re.search(r'<body[^>]*>(.*?)</body>', content, re.IGNORECASE | re.DOTALL)
        if not body_match:
            continue
        body = body_match.group(1)
        
        # Clean toolbar tables/iframes
        body = re.sub(r'<table[^>]*class="TableStyle-vTableMasterPageHeader".*?</table>', '', body, flags=re.IGNORECASE | re.DOTALL)
        body = re.sub(r'<iframe[^>]*src="[^"]*Toolbar\.htm"[^>]*>.*?</iframe>', '', body, flags=re.IGNORECASE | re.DOTALL)
        
        # Clean script tags
        body = re.sub(r'<script\b[^>]*>.*?</script>', '', body, flags=re.IGNORECASE | re.DOTALL)
        
        # Rewrite src="..." attributes
        def repl_src(m):
            src = m.group(1) or m.group(2) or ""
            resolved, _ = resolve_path(file, src)
            if resolved:
                return f'src="{resolved}"'
            return m.group(0)
            
        body = re.sub(r'\bsrc=(?:"([^"]*)"|\'([^\']*)\')', repl_src, body, flags=re.IGNORECASE)
        
        # Rewrite href="..." attributes
        def repl_href(m):
            href = m.group(1) or m.group(2) or ""
            resolved, anchor = resolve_path(file, href)
            if resolved is None:
                if href.startswith("#"):
                    local_id = get_page_id(file)
                    return f'href="#{local_id}_{href[1:]}"'
                return m.group(0)
                
            if resolved in unique_files_set:
                page_id = get_page_id(resolved)
                if anchor:
                    return f'href="#{page_id}_{anchor}"'
                else:
                    return f'href="#{page_id}"'
            else:
                return f'href="{resolved}"'
                
        body = re.sub(r'\bhref=(?:"([^"]*)"|\'([^\']*)\')', repl_href, body, flags=re.IGNORECASE)
        
        # Rewrite id="..." and name="..." to prevent collisions
        page_id = get_page_id(file)
        def repl_id_name(m):
            attr = m.group(1)
            quote = m.group(2)
            val = m.group(3)
            if val.startswith("page_") or val.startswith("mctoolbar_"):
                return m.group(0)
            return f'{attr}={quote}{page_id}_{val}{quote}'
            
        body = re.sub(r'\b(id|name)=(["\'])(.*?)\2', repl_id_name, body, flags=re.IGNORECASE)
        
        # Write wrapped page content
        out.write(f'<div class="chm-page" id="{page_id}">\n')
        out.write(body)
        out.write('\n</div>\n\n')
        
    out.write('</body>\n</html>\n')

print(f"Successfully compiled merged HTML!")


# 6. Run Edge Headless PDF Printing
print("5. Rendering and printing to PDF using Microsoft Edge (Headless)...")
if os.path.exists(output_pdf_path):
    os.remove(output_pdf_path)

cmd = [
    msedge_path,
    "--headless",
    "--disable-gpu",
    f"--print-to-pdf={output_pdf_path}",
    output_html_path
]

print("Executing Edge background conversion process...")
try:
    # Set a generous 10-minute timeout for the massive 5,533 page rendering job
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=600)
    if os.path.exists(output_pdf_path) and os.path.getsize(output_pdf_path) > 0:
        mb_size = round(os.path.getsize(output_pdf_path) / (1024 * 1024), 2)
        print(f"\nSUCCESS!!! Compiled PDF created at: {output_pdf_path} ({mb_size} MB)")
    else:
        print("\nFailed to create PDF. Exited silently.")
        print("Stdout:", res.stdout.decode('utf-8', errors='ignore'))
        print("Stderr:", res.stderr.decode('utf-8', errors='ignore'))
except subprocess.TimeoutExpired:
    print("\nError: Edge print job timed out after 10 minutes.")
except Exception as e:
    print(f"\nAn error occurred during print job execution: {e}")
