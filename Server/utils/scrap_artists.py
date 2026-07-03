import os
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
import time
import json
import re
from pathlib import Path
import string

class UgandanArtistsScraper:
    def __init__(self):
        self.base_url = "https://www.howwe.ug"
        self.artists = []
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
        })
        
        # Create main Artists folder
        self.main_folder = Path("Artists")
        self.main_folder.mkdir(exist_ok=True)
        
        # Create images folder with alphabet subfolders (A-Z only)
        self.images_folder = self.main_folder / "images"
        self.images_folder.mkdir(exist_ok=True)
        
        # Create alphabet subfolders A-Z only
        self.alphabet_folders = {}
        for letter in string.ascii_uppercase:
            folder = self.images_folder / letter
            folder.mkdir(exist_ok=True)
            self.alphabet_folders[letter] = folder

    def sanitize_filename(self, name):
        """Sanitize artist name to be used as filename"""
        # Remove special characters and replace spaces with underscores
        name = re.sub(r'[<>:"/\\|?*]', '', name)
        name = re.sub(r'\s+', '_', name)
        return name.strip()

    def get_artist_letter(self, name):
        """Determine which alphabet folder an artist belongs to"""
        if not name:
            return None
        first_char = name[0].upper()
        if first_char in string.ascii_uppercase:
            return first_char
        else:
            # Not an alphabet letter, return None to exclude
            return None

    def is_valid_artist_name(self, name):
        """Check if artist name starts with a valid alphabet letter"""
        if not name:
            return False
        first_char = name[0].upper()
        return first_char in string.ascii_uppercase

    def scrape_artist_page(self, letter):
        """Scrape artists from a specific alphabet page"""
        print(f"📋 Scraping artists starting with '{letter}'...")
        
        # Build URL for the specific letter
        url = f"{self.base_url}/artists-az/{letter}"
        
        try:
            response = self.session.get(url, timeout=15)
            response.raise_for_status()
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # Find all artist links in the grid
            artist_links = soup.select('ul.grid li a, ul.grid div li a')
            
            count = 0
            for link in artist_links:
                # Skip if it's a "See More" or other non-artist link
                href = link.get('href', '')
                if not href or href.startswith('#') or 'artists' in href.lower() and not href.startswith('/'):
                    continue
                
                # Get artist name from the span or h3
                name_span = link.find('span')
                if name_span:
                    artist_name = name_span.get_text(strip=True)
                    # Check if this is a valid artist name (not "See More" etc.)
                    if not artist_name or artist_name in ['See More', 'View All', '‹', '›']:
                        continue
                else:
                    # Try to get from the link text
                    artist_name = link.get_text(strip=True)
                    if not artist_name or len(artist_name) < 2:
                        continue
                
                # Skip artists that don't start with an alphabet letter
                if not self.is_valid_artist_name(artist_name):
                    continue
                
                # Skip if the first letter doesn't match the current page
                if artist_name[0].upper() != letter:
                    continue
                
                # Get song count if available
                song_count = 0
                song_span = link.find('span', class_='text-gray-400')
                if song_span:
                    text = song_span.get_text(strip=True)
                    numbers = re.findall(r'\d+', text)
                    if numbers:
                        song_count = int(numbers[0])
                
                # Get profile URL
                profile_url = urljoin(self.base_url, href)
                
                # Check if this artist already exists
                exists = False
                for artist in self.artists:
                    if artist['name'] == artist_name:
                        exists = True
                        break
                
                if not exists and not artist_name.startswith('See More'):
                    artist_data = {
                        'name': artist_name,
                        'slug': href.strip('/'),
                        'song_count': song_count,
                        'profile_url': profile_url,
                        'image_filename': '',
                        'image_url': None,
                        'local_image_path': ''
                    }
                    self.artists.append(artist_data)
                    count += 1
            
            print(f"   ✅ Found {count} valid artists starting with '{letter}'")
            return count
            
        except Exception as e:
            print(f"   ❌ Error scraping letter {letter}: {e}")
            return 0

    def scrape_all_artists(self):
        """Scrape artists from all alphabet pages A-Z only"""
        print("🔄 Scraping artists from A to Z...")
        print("="*60)
        
        total = 0
        
        # Scrape A-Z only
        for letter in string.ascii_uppercase:
            total += self.scrape_artist_page(letter)
            time.sleep(1)  # Be respectful to the server
        
        print("="*60)
        print(f"✅ Total artists found: {len(self.artists)}")
        
        # Remove any duplicates that might have slipped through
        seen = set()
        unique_artists = []
        for artist in self.artists:
            if artist['name'] not in seen:
                seen.add(artist['name'])
                unique_artists.append(artist)
        self.artists = unique_artists
        
        # Final filter: only keep artists with valid alphabet starting letters
        self.artists = [a for a in self.artists if self.is_valid_artist_name(a['name'])]
        
        print(f"✅ Valid artists (A-Z only): {len(self.artists)}")

    def download_artist_images(self):
        """Download images for all artists and organize by alphabet"""
        print("\n🖼️ Downloading artist images...")
        print("="*60)
        
        downloaded = 0
        failed = 0
        no_image = 0
        skipped = 0
        
        for i, artist in enumerate(self.artists, 1):
            # Skip if artist name doesn't start with a valid alphabet letter
            if not self.is_valid_artist_name(artist['name']):
                skipped += 1
                continue
            
            try:
                # Get artist page to find the image
                profile_url = artist['profile_url']
                response = self.session.get(profile_url, timeout=10)
                response.raise_for_status()
                soup = BeautifulSoup(response.text, 'html.parser')
                
                # Find the artist image
                img = None
                
                # Try different selectors
                img_tags = soup.select('figure img, .artist-image img, .profile-image img, .cover-image img')
                for img_tag in img_tags:
                    src = img_tag.get('src')
                    if src and 'avatar' not in src.lower() and 'default' not in src.lower():
                        if src.startswith('http'):
                            img = src
                            break
                        else:
                            img = urljoin(self.base_url, src)
                            break
                
                # If no image found, try looking for any large image
                if not img:
                    all_images = soup.find_all('img')
                    for img_tag in all_images:
                        src = img_tag.get('src')
                        if src and 'avatar' not in src.lower() and 'default' not in src.lower():
                            # Check if it's a reasonable size
                            width = img_tag.get('width')
                            height = img_tag.get('height')
                            if width and height and int(width) > 100 and int(height) > 100:
                                img = urljoin(self.base_url, src)
                                break
                
                if not img:
                    no_image += 1
                    artist['image_url'] = None
                    artist['local_image_path'] = ''
                    continue
                
                # Determine file extension
                parsed_url = urlparse(img)
                path = parsed_url.path
                if '.' in path:
                    ext = '.' + path.split('.')[-1].split('?')[0]
                    if ext.lower() not in ['.jpg', '.jpeg', '.png', '.webp', '.gif']:
                        ext = '.jpg'
                else:
                    ext = '.jpg'
                
                # Sanitize filename and create path
                safe_name = self.sanitize_filename(artist['name'])
                filename = f"{safe_name}{ext}"
                letter = self.get_artist_letter(artist['name'])
                
                # Skip if letter is None (shouldn't happen as we filtered earlier)
                if not letter:
                    skipped += 1
                    continue
                    
                folder = self.alphabet_folders.get(letter)
                if not folder:
                    skipped += 1
                    continue
                    
                image_path = folder / filename
                
                # Download image
                img_response = self.session.get(img, timeout=10)
                img_response.raise_for_status()
                
                with open(image_path, 'wb') as f:
                    f.write(img_response.content)
                
                # Update artist data with local path (relative to main folder)
                local_path = f"images/{letter}/{filename}"
                artist['image_url'] = img
                artist['image_filename'] = filename
                artist['image_folder'] = letter
                artist['local_image_path'] = local_path
                
                downloaded += 1
                if downloaded % 10 == 0:
                    print(f"   📥 Downloaded {downloaded} images...")
                    
                time.sleep(0.1)  # Be respectful
                
            except Exception as e:
                failed += 1
                artist['image_url'] = None
                artist['local_image_path'] = ''
                if failed <= 5:  # Only print first few errors
                    print(f"   ⚠️ Failed to download for {artist['name']}: {e}")
        
        print("="*60)
        print(f"✅ Downloaded: {downloaded} images")
        print(f"❌ Failed: {failed}")
        print(f"📷 No image found: {no_image}")
        if skipped > 0:
            print(f"⏭️  Skipped: {skipped} artists (non-alphabet names)")

    def create_summary_file(self):
        """Create a detailed summary text file"""
        summary_path = self.main_folder / "summary.txt"
        
        sorted_artists = sorted(self.artists, key=lambda x: x.get('song_count', 0), reverse=True)
        total_songs = sum(artist.get('song_count', 0) for artist in self.artists)
        artists_with_images = len([a for a in self.artists if a.get('local_image_path')])
        
        with open(summary_path, 'w', encoding='utf-8') as f:
            f.write("="*80 + "\n")
            f.write("UGANDAN ARTISTS SCRAPING SUMMARY (A-Z ONLY)\n")
            f.write("="*80 + "\n\n")
            
            f.write(f"Scraping Date: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"Source URL: https://www.howwe.ug/artists-az/\n")
            f.write(f"Note: Only artists starting with A-Z are included\n")
            f.write(f"Artists starting with numbers or special characters are EXCLUDED\n\n")
            
            f.write("📊 STATISTICS\n")
            f.write("-"*80 + "\n")
            f.write(f"Total Artists Found: {len(self.artists)}\n")
            f.write(f"Total Songs: {total_songs}\n")
            f.write(f"Artists with Images: {artists_with_images}\n")
            
            # Count artists per letter
            f.write(f"\n📁 ARTISTS BY ALPHABET\n")
            f.write("-"*80 + "\n")
            letter_counts = {}
            for artist in self.artists:
                letter = self.get_artist_letter(artist['name'])
                if letter:
                    letter_counts[letter] = letter_counts.get(letter, 0) + 1
            
            for letter in sorted(letter_counts.keys()):
                f.write(f"   {letter}: {letter_counts[letter]} artists\n")
            
            f.write(f"\n🏆 TOP 20 ARTISTS BY SONG COUNT\n")
            f.write("-"*80 + "\n")
            f.write(f"{'#':<4} {'Artist Name':<35} {'Songs':<10} {'Image Path':<30}\n")
            f.write("-"*80 + "\n")
            
            for i, artist in enumerate(sorted_artists[:20], 1):
                img_path = artist.get('local_image_path', 'No Image')
                f.write(f"{i:<4} {artist['name']:<35} {artist.get('song_count', 0):<10} {img_path:<30}\n")
            
            if len(sorted_artists) > 20:
                f.write(f"\n... and {len(sorted_artists) - 20} more artists\n")
            
            f.write(f"\n📁 COMPLETE ARTIST LIST\n")
            f.write("-"*80 + "\n")
            f.write(f"{'Artist Name':<40} {'Songs':<10} {'Image Path':<40}\n")
            f.write("-"*80 + "\n")
            
            for artist in sorted_artists:
                img_path = artist.get('local_image_path', 'No Image')
                f.write(f"{artist['name']:<40} {artist.get('song_count', 0):<10} {img_path:<40}\n")
        
        print(f"\n📄 Summary file created: {summary_path}")

    def save_artists_json(self):
        """Save artist data to a JSON file"""
        json_path = self.main_folder / "artists.json"
        
        json_data = []
        for artist in self.artists:
            json_data.append({
                'name': artist['name'],
                'slug': artist['slug'],
                'song_count': artist.get('song_count', 0),
                'profile_url': artist.get('profile_url', ''),
                'image_url': artist.get('image_url', ''),
                'image_filename': artist.get('image_filename', ''),
                'image_folder': artist.get('image_folder', ''),
                'local_image_path': artist.get('local_image_path', '')
            })
        
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(json_data, f, indent=2, ensure_ascii=False)
        
        print(f"💾 Data saved to: {json_path}")

    def print_summary(self):
        """Print a summary to console"""
        print("\n" + "="*80)
        print("📊 SCRAPING COMPLETE - SUMMARY")
        print("="*80)
        
        sorted_artists = sorted(self.artists, key=lambda x: x.get('song_count', 0), reverse=True)
        total_songs = sum(artist.get('song_count', 0) for artist in self.artists)
        artists_with_images = len([a for a in self.artists if a.get('local_image_path')])
        
        print(f"\n📈 Total Artists (A-Z only): {len(self.artists)}")
        print(f"🎵 Total Songs: {total_songs}")
        print(f"🖼️  Images Downloaded: {artists_with_images}")
        print(f"📁 Main Folder: {self.main_folder.absolute()}")
        print(f"🖼️  Images Folder: {self.images_folder.absolute()}")
        print(f"ℹ️  Artists starting with numbers/special characters are EXCLUDED")
        
        print("\n📁 Folder Structure:")
        print("-"*50)
        print(f"📁 {self.main_folder.name}/")
        print(f"   📁 images/")
        for letter in sorted(self.alphabet_folders.keys()):
            folder = self.alphabet_folders[letter]
            img_files = list(folder.glob('*'))
            if img_files:
                print(f"      📁 {letter}/ ({len(img_files)} images)")
            else:
                print(f"      📁 {letter}/ (empty)")
        
        print(f"\n🏆 Top 5 Artists:")
        print("-"*50)
        for i, artist in enumerate(sorted_artists[:5], 1):
            img_path = artist.get('local_image_path', 'No Image')
            print(f"{i}. {artist['name']} - {artist.get('song_count', 0)} songs")
            print(f"   📍 Image: {img_path}")
        
        print("\n" + "="*80)

def main():
    print("🎵 Ugandan Artists A-Z Scraper")
    print("="*50)
    print(f"Output folder: Artists/")
    print(f"Images will be organized by alphabet in: Artists/images/[A-Z]/")
    print(f"⚠️  ONLY artists starting with A-Z will be included")
    print(f"⚠️  Artists starting with 0-9 or special characters will be IGNORED")
    print("="*50 + "\n")
    
    scraper = UgandanArtistsScraper()
    
    # Scrape all artists A-Z (excluding 0-9 and special characters)
    scraper.scrape_all_artists()
    
    if not scraper.artists:
        print("\n❌ No artists found. Please check the website structure.")
        return
    
    # Download images
    scraper.download_artist_images()
    
    # Create summary file
    scraper.create_summary_file()
    
    # Save JSON data
    scraper.save_artists_json()
    
    # Print console summary
    scraper.print_summary()
    
    print("\n✨ Scraping completed successfully!")
    print(f"📁 Check the '{scraper.main_folder}' folder for all data.")
    print(f"   - images/[A-Z]/  : Artist images organized by first letter")
    print(f"   - summary.txt    : Detailed summary of all artists")
    print(f"   - artists.json   : Complete data with local image paths")
    print(f"   - Artists with non-alphabet names have been IGNORED")

if __name__ == "__main__":
    main()