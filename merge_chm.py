# merge_chm.py
import re
import os
import urllib.parse
import sys
import subprocess
import shutil
import argparse

def find_msedge():
    """Detects Microsoft Edge application path on Windows."""
    paths = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ]
    for p in paths:
        if os.path.exists(p):
            return p
            
    # Try finding in PATH using 'where'
    try:
        res = subprocess.run(["where", "msedge"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if res.returncode == 0:
            return res.stdout.splitlines()[0].strip()
    except Exception:
        pass
        
    return None

def adjust_css_urls(css_content, css_file_path):
    """Adjusts background image url() paths in CSS when merging into a single root file."""
    def repl_url(match):
        url_path = match.group(1) or match.group(2) or match.group(3) or ""
        url_path = url_path.strip()
        
        # Keep absolute, protocol-based, or data URIs unchanged
        if url_path.startswith(("http://", "https://", "data:", "/")) or url_path.startswith("#"):
            return match.group(0)
            
        css_dir = os.path.dirname(css_file_path)
        joined = os.path.join(css_dir, url_path)
        normalized = os.path.normpath(joined).replace("\\", "/")
        return f"url('{normalized}')"

    pattern = r'url\(\s*(?:\'([^\']*)\'|"([^"]*)"|([^\)]*))\s*\)'
    return re.sub(pattern, repl_url, css_content, flags=re.IGNORECASE)

def resolve_path(current_page_path, rel_path):
    """Resolves relative link path relative to the current page's directory."""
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
    """Creates a unique HTML element ID based on the file's path."""
    normalized = page_path.lower().replace("\\", "/").strip("/")
    safe_id = re.sub(r'[^a-z0-9_-]', '_', normalized)
    return f"page_{safe_id}"


def main():
    parser = argparse.ArgumentParser(description="Generic CHM to PDF converter using Windows hh.exe and MS Edge.")
    parser.add_argument("chm_file", nargs="?", help="Path to the CHM file to convert. If omitted, will search the current folder.")
    parser.add_argument("--keep-temp", action="store_true", help="Keep decompiled temporary HTML folder and files after conversion.")
    args = parser.parse_args()

    # 1. Resolve CHM file
    chm_path = args.chm_file
    if not chm_path:
        # Auto-search current directory for a single CHM
        chm_files = [f for f in os.listdir(".") if f.lower().endswith(".chm")]
        if len(chm_files) == 1:
            chm_path = chm_files[0]
            print(f"Auto-detected CHM file in current directory: {chm_path}")
        elif len(chm_files) > 1:
            print(f"Error: Multiple CHM files found in this folder. Please specify one explicitly:\n  python merge_chm.py <filename.chm>")
            sys.exit(1)
        else:
            print("Error: No CHM file specified and none found in the current folder.")
            sys.exit(1)

    chm_path = os.path.abspath(chm_path)
    if not os.path.exists(chm_path):
        print(f"Error: CHM file not found: {chm_path}")
        sys.exit(1)

    # Establish working directories
    script_dir = os.path.dirname(os.path.abspath(__file__))
    chm_basename = os.path.splitext(os.path.basename(chm_path))[0]
    
    # We ALWAYS perform decompilation inside the script's directory to ensure write permissions.
    # This prevents failures when trying to write to read-only paths (e.g. C:\Program Files)
    extracted_dir = os.path.join(script_dir, f"_extracted_{chm_basename}")
    output_html_path = os.path.join(extracted_dir, "merged.html")
    merged_css_path = os.path.join(extracted_dir, "merged_style.css")
    
    # Default to placing output PDF alongside the source CHM.
    # If that path is write-protected, fallback to the script's folder.
    chm_dir = os.path.dirname(chm_path)
    output_pdf_path = os.path.join(chm_dir, f"{chm_basename}.pdf")
    
    # Test if the CHM directory is writeable
    is_chm_dir_writeable = False
    try:
        test_file = os.path.join(chm_dir, ".write_test")
        with open(test_file, "w") as f:
            f.write("")
        os.remove(test_file)
        is_chm_dir_writeable = True
    except Exception:
        pass
        
    if not is_chm_dir_writeable:
        output_pdf_path = os.path.join(script_dir, f"{chm_basename}.pdf")
        print(f"[WARNING] Source CHM directory is read-only or write-protected.")
        print(f"[WARNING] Fallback: PDF will be saved to: {output_pdf_path}")

    # 2. Check for MS Edge
    msedge_path = find_msedge()
    if not msedge_path:
        print("Error: Microsoft Edge was not found on this system. Headless printing is not possible.")
        sys.exit(1)

    print("==================================================")
    print(f"Starting Conversion Pipeline")
    print(f"Source CHM:   {chm_path}")
    print(f"Output PDF:   {output_pdf_path}")
    print(f"Edge Binary:  {msedge_path}")
    print("==================================================")

    # 3. Decompile CHM
    print("\n1. Decompiling CHM file...")
    if os.path.exists(extracted_dir):
        print(f"  Cleaning existing folder: {extracted_dir}...")
        shutil.rmtree(extracted_dir)
        
    cmd_decompile = ["hh.exe", "-decompile", extracted_dir, chm_path]
    res_dec = subprocess.run(cmd_decompile, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if not os.path.exists(extracted_dir):
        print(f"Error: Decompilation failed. hh.exe returned status: {res_dec.returncode}")
        sys.exit(1)
    print("  Decompilation completed successfully.")

    # Find the HHC file
    hhc_files = [f for f in os.listdir(extracted_dir) if f.lower().endswith(".hhc")]
    if not hhc_files:
        print("Error: No table of contents (.hhc) file found inside extracted folder. Cannot construct reading order.")
        sys.exit(1)
    hhc_path = os.path.join(extracted_dir, hhc_files[0])
    print(f"  Found Table of Contents file: {hhc_files[0]}")

    # 4. Parse HHC File
    print("\n2. Parsing Table of Contents (_Temp.hhc)...")
    with open(hhc_path, "r", encoding="utf-8", errors="ignore") as f:
        hhc_content = f.read()

    # Match Local page paths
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
    print(f"  Total TOC references: {len(matches)}")
    print(f"  Unique topics:        {len(unique_files)}")

    # Check existence & map paths
    existing_files = []
    for file in unique_files:
        full_path = os.path.normpath(os.path.join(extracted_dir, file))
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

    print(f"  Verified existing files: {len(existing_files)} / {len(unique_files)}")
    if not existing_files:
        print("Error: No valid HTML topic files exist inside the decompiled folder.")
        sys.exit(1)

    # 5. Collect and Merge Stylesheets
    print("\n3. Compiling stylesheets into a single stylesheet...")
    stylesheets_set = set()
    for file in existing_files:
        full_path = os.path.join(extracted_dir, file)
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
    print(f"  Found {len(stylesheets)} unique stylesheets.")

    merged_css_content = ""
    for css in stylesheets:
        full_css_path = os.path.join(extracted_dir, css)
        if os.path.exists(full_css_path):
            with open(full_css_path, "r", encoding="utf-8", errors="ignore") as f:
                css_data = f.read()
            # Adjust url() links relative to extracted/ root
            adjusted_data = adjust_css_urls(css_data, css)
            merged_css_content += f"\n/* --- START OF {css} --- */\n"
            merged_css_content += adjusted_data + "\n"

    with open(merged_css_path, "w", encoding="utf-8") as f:
        f.write(merged_css_content)
    print("  Merged stylesheets written successfully.")

    # 6. Generate Merged HTML
    print("\n4. Merging all HTML pages into a single merged.html...")
    with open(output_html_path, "w", encoding="utf-8") as out:
        out.write('<!DOCTYPE html>\n<html>\n<head>\n')
        out.write('    <meta charset="utf-8">\n')
        out.write(f'    <title>{chm_basename} Help</title>\n')
        out.write('    <link rel="stylesheet" href="merged_style.css">\n')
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
            /* Strip non-standard headers and toolbars */
            iframe, .MCTopicToolbar_0, #mctoolbar_1250046588_0 {
                display: none !important;
            }
        </style>\n''')
        out.write('</head>\n<body>\n')
        
        processed_count = 0
        for file in existing_files:
            processed_count += 1
            if processed_count % 500 == 0 or processed_count == len(existing_files):
                print(f"  Merged {processed_count} / {len(existing_files)} pages...")
                
            full_path = os.path.join(extracted_dir, file)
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
            
            # Rewrite id="..." and name="..."
            page_id = get_page_id(file)
            def repl_id_name(m):
                attr = m.group(1)
                quote = m.group(2)
                val = m.group(3)
                if val.startswith("page_") or val.startswith("mctoolbar_"):
                    return m.group(0)
                return f'{attr}={quote}{page_id}_{val}{quote}'
            body = re.sub(r'\b(id|name)=(["\'])(.*?)\2', repl_id_name, body, flags=re.IGNORECASE)
            
            # Write page section
            out.write(f'<div class="chm-page" id="{page_id}">\n')
            out.write(body)
            out.write('\n</div>\n\n')
            
        out.write('</body>\n</html>\n')
    print("  Compilation of merged HTML completed.")

    # 7. Render PDF with Edge Headless
    print("\n5. Printing compiled HTML to PDF with MS Edge Headless...")
    if os.path.exists(output_pdf_path):
        os.remove(output_pdf_path)

    cmd_pdf = [
        msedge_path,
        "--headless",
        "--disable-gpu",
        f"--print-to-pdf={output_pdf_path}",
        output_html_path
    ]

    try:
        # Limit to 15-minute wait time for massive CHM files
        res = subprocess.run(cmd_pdf, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=900)
        if os.path.exists(output_pdf_path) and os.path.getsize(output_pdf_path) > 0:
            mb_size = round(os.path.getsize(output_pdf_path) / (1024 * 1024), 2)
            print("==================================================")
            print(f"SUCCESS!!! PDF created successfully!")
            print(f"Output File: {output_pdf_path} ({mb_size} MB)")
            print("==================================================")
        else:
            print("\nError: Edge print completed but PDF was empty or not generated.")
            print("Stdout:", res.stdout.decode('utf-8', errors='ignore'))
            print("Stderr:", res.stderr.decode('utf-8', errors='ignore'))
            sys.exit(1)
    except subprocess.TimeoutExpired:
        print("\nError: Edge layout and print job exceeded the maximum limit of 15 minutes.")
        sys.exit(1)
    except Exception as e:
        print(f"\nError: An error occurred during print job: {e}")
        sys.exit(1)

    # 8. Clean up
    if not args.keep_temp:
        print("\n6. Cleaning up decompiled temporary folder...")
        try:
            shutil.rmtree(extracted_dir)
            print("  Temporary directory removed.")
        except Exception as e:
            print(f"  Warning: Could not remove temporary directory {extracted_dir}: {e}")
    else:
        print(f"\n6. Keeping decompiled assets at: {extracted_dir}")

if __name__ == "__main__":
    main()
