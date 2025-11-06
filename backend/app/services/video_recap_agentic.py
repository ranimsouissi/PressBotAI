import os
import datetime
import requests
import cv2
import numpy as np
import ffmpeg
import asyncio
from mutagen.mp3 import MP3
import re
import edge_tts
import feedparser
from datetime import timedelta

from langgraph.graph import StateGraph, END
from langchain_ollama import OllamaLLM

# ========================
# Config & cache
# ========================
CACHE_DAYS = 7
GENERATED_IMAGES_DIR = "generated_images"
NARRATION_FILE = "narration.mp3"
SUMMARY_FILE = "summary.txt"

def is_file_recent(path):
    if not os.path.exists(path):
        return False
    mod_time = datetime.datetime.fromtimestamp(os.path.getmtime(path))
    age_days = (datetime.datetime.now(datetime.timezone.utc) - mod_time.replace(tzinfo=datetime.timezone.utc)).days
    return age_days < CACHE_DAYS

def clear_cache():
    """Clear all cached files to force regeneration"""
    import shutil
    if os.path.exists(GENERATED_IMAGES_DIR):
        shutil.rmtree(GENERATED_IMAGES_DIR)
    if os.path.exists(NARRATION_FILE):
        os.remove(NARRATION_FILE)
    if os.path.exists(SUMMARY_FILE):
        os.remove(SUMMARY_FILE)
    print("🗑️ Cache cleared!")

# ========================
# RSS Fetching - Using your existing RSS feeds
# ========================
def fetch_from_rss(days=7, max_articles=50):
    """Fetch articles directly from RSS feeds - using your platform's feeds"""
    from app.services.rss_service import RSS_FEEDS
    
    articles = []
    cutoff_date = datetime.datetime.now(datetime.timezone.utc) - timedelta(days=days)
    
    print(f"📡 Fetching from {len(RSS_FEEDS)} RSS feeds (last {days} days)...")
    
    for source, feed_url in RSS_FEEDS.items():
        try:
            # Remove timeout parameter - not supported in your feedparser version
            feed = feedparser.parse(feed_url)
            
            if not feed.entries:
                print(f"  ⚠️ {source}: No entries")
                continue
            
            feed_count = 0
            for entry in feed.entries[:15]:  # Top 15 from each feed
                try:
                    # Parse published date
                    if hasattr(entry, 'published_parsed') and entry.published_parsed:
                        pub_date = datetime.datetime(*entry.published_parsed[:6], tzinfo=datetime.timezone.utc)
                    elif hasattr(entry, 'updated_parsed') and entry.updated_parsed:
                        pub_date = datetime.datetime(*entry.updated_parsed[:6], tzinfo=datetime.timezone.utc)
                    else:
                        pub_date = datetime.datetime.now(datetime.timezone.utc)
                    
                    # Only include recent articles
                    if pub_date >= cutoff_date:
                        articles.append({
                            'title': entry.get('title', 'No title'),
                            'source': source,
                            'link': entry.get('link', ''),
                            'published_at': pub_date,
                            'summary': entry.get('summary', entry.get('description', ''))[:200]
                        })
                        feed_count += 1
                except Exception as e:
                    continue
            
            if feed_count > 0:
                print(f"  ✅ {source}: {feed_count} articles")
                
        except Exception as e:
            print(f"  ❌ {source}: {str(e)[:50]}")
    
    # Sort by date, most recent first
    articles.sort(key=lambda x: x['published_at'], reverse=True)
    
    # Return top N articles
    result = articles[:max_articles]
    print(f"📰 Total collected: {len(result)} articles\n")
    return result

# ========================
# Summarize articles
# ========================
def summarize_articles(articles):
    if not articles or len(articles) == 0:
        print("⚠️ No articles found, using placeholder.")
        return """This is PressBot, your weekly news digest. 
        
This week, we're gathering the latest stories from around the world. 

Stay tuned for comprehensive coverage of breaking news and important developments.

With PressBot, you'll always stay informed. Visit our website for real-time updates."""
    
    llm = OllamaLLM(model="mistral:latest")
    
    # Build article context
    article_text = ""
    for i, art in enumerate(articles[:12], 1):
        title = art.get('title', 'Untitled')
        source = art.get('source', 'Unknown')
        article_text += f"{i}. {title} (Source: {source})\n"
    
    prompt = f"""You are a professional news anchor writing a script for a 60-90 second video news digest.

CRITICAL INSTRUCTIONS:
- Start with: "This is PressBot, your weekly news digest. This past week..."
- End with: "With PressBot, you'll always stay informed. Visit our website for the latest updates."
- DO NOT write "Scene 1", "Scene 2" or ANY scene markers
- DO NOT use brackets like [Scene 1] or [Introduction]
- Write ONLY the spoken narration in natural, flowing language
- Use transitions like "Meanwhile", "In other developments", "Also this week"
- Keep each topic to 2-3 sentences
- Make it sound like BBC News or Al Jazeera shorts
- Be professional, clear, and engaging

Here are this week's top stories:
{article_text}

Write the complete narration script (intro + stories + outro):"""

    try:
        print("🧠 Generating script with LLM...")
        response = llm.generate([prompt])
        script = response.generations[0][0].text.strip()
    except Exception as e:
        print(f"⚠️ LLM generation failed: {e}")
        # Simple fallback script
        script = f"""This is PressBot, your weekly news digest. 

This past week brought major developments across the globe. {articles[0]['title']}. 

Meanwhile, {articles[1]['title'] if len(articles) > 1 else 'other important stories continue to unfold'}. 

With PressBot, you'll always stay informed. Visit our website for the latest updates."""
    
    # AGGRESSIVE cleaning of scene markers
    script = re.sub(r'\b[Ss]cene\s+\d+[\s:.\-]*', '', script)
    script = re.sub(r'\[[^\]]*[Ss]cene[^\]]*\]', '', script)
    script = re.sub(r'\[[^\]]*\]', '', script)
    script = re.sub(r'\([^\)]*[Ss]cene[^\)]*\)', '', script)
    script = re.sub(r'\*\*[^\*]*\*\*', '', script)
    script = re.sub(r'\n\s*\n\s*\n', '\n\n', script)
    
    # Save to file
    with open(SUMMARY_FILE, 'w', encoding='utf-8') as f:
        f.write(script)
    
    print(f"📝 Script preview:\n{script[:200]}...\n")
    return script

# ========================
# Generate images
# ========================
def generate_images_for_summary(summary_text):
    os.makedirs(GENERATED_IMAGES_DIR, exist_ok=True)
    
    # Split by paragraphs
    paragraphs = [p.strip() for p in summary_text.split('\n\n') if len(p.strip()) > 30]
    
    if len(paragraphs) < 3:
        sentences = re.split(r'(?<=[.!?])\s+(?=[A-Z])', summary_text)
        paragraphs = [s for s in sentences if len(s.strip()) > 30]
    
    # Expand short paragraphs
    if len(paragraphs) < 6:
        expanded = []
        for p in paragraphs:
            if len(p) > 150:
                mid = len(p) // 2
                split_point = p.find('. ', mid)
                if split_point > 0:
                    expanded.extend([p[:split_point+1], p[split_point+2:]])
                else:
                    expanded.append(p)
            else:
                expanded.append(p)
        paragraphs = expanded
    
    paragraphs = paragraphs[:10]
    
    img_paths = []
    print(f"🖼️ Generating {len(paragraphs)} images...")

    for i, segment in enumerate(paragraphs):
        img_path = os.path.join(GENERATED_IMAGES_DIR, f"scene_{i}.png")
        
        # Clean segment for prompt
        clean_segment = re.sub(r'(This is PressBot|Visit our website|stay informed)', '', segment)
        clean_segment = clean_segment[:120].strip()
        
        if not os.path.exists(img_path):
            prompt = f"professional news photography, journalism, high quality: {clean_segment}"
            url = f"https://image.pollinations.ai/prompt/{requests.utils.quote(prompt)}&width=1280&height=720&nologo=true"
            
            try:
                response = requests.get(url, timeout=30)
                response.raise_for_status()
                with open(img_path, "wb") as f:
                    f.write(response.content)
                print(f"  ✅ Image {i+1}/{len(paragraphs)}")
            except Exception as e:
                print(f"  ⚠️ Failed image {i}: {e}")
                # Branded fallback
                img = np.zeros((720, 1280, 3), dtype=np.uint8)
                for y in range(720):
                    color = int(20 + (y / 720) * 40)
                    img[y, :] = [color, color // 2, 0]
                cv2.putText(img, "PressBot", (500, 360), cv2.FONT_HERSHEY_BOLD, 3, (255, 255, 255), 4)
                cv2.imwrite(img_path, img)
        
        img_paths.append(img_path)
    
    return img_paths

# ========================
# TTS narration
# ========================
async def generate_tts(summary_text):
    communicate = edge_tts.Communicate(
        summary_text, 
        voice="en-US-GuyNeural",
        rate="+0%",
        pitch="+0Hz"
    )
    await communicate.save(NARRATION_FILE)
    print("🎙️ Narration created.")
    return NARRATION_FILE

# ========================
# Video effects
# ========================
def apply_subtle_motion(img, frame_size, progress):
    """Subtle zoom effect"""
    h, w = img.shape[:2]
    scale = 1.0 + (progress * 0.08)
    
    new_w = int(w * scale)
    new_h = int(h * scale)
    
    scaled = cv2.resize(img, (new_w, new_h), interpolation=cv2.INTER_LINEAR)
    
    pan_x = int((new_w - frame_size[0]) * 0.5)
    pan_y = int((new_h - frame_size[1]) * 0.5)
    
    start_x = max(0, min(pan_x, new_w - frame_size[0]))
    start_y = max(0, min(pan_y, new_h - frame_size[1]))
    
    cropped = scaled[start_y:start_y + frame_size[1], start_x:start_x + frame_size[0]]
    return cropped

def create_crossfade(img1, img2, progress):
    """Smooth crossfade"""
    eased = progress * progress * (3.0 - 2.0 * progress)
    return cv2.addWeighted(img1, 1 - eased, img2, eased, 0)

def add_text_overlay(frame, text, position='bottom', opacity=0.7):
    """Add text overlay"""
    h, w = frame.shape[:2]
    overlay = frame.copy()
    
    if position == 'bottom':
        cv2.rectangle(overlay, (0, h-80), (w, h), (0, 0, 0), -1)
        text_y = h - 30
    else:
        cv2.rectangle(overlay, (0, 0), (w, 80), (0, 0, 0), -1)
        text_y = 50
    
    result = cv2.addWeighted(overlay, opacity, frame, 1 - opacity, 0)
    cv2.putText(result, text, (40, text_y), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (255, 255, 255), 2, cv2.LINE_AA)
    
    return result

# ========================
# Video creation
# ========================
def create_video(summary_text, images, narration_path, output_path=None):
    frame_size = (1280, 720)
    fps = 30
    transition_duration = 0.8

    audio = MP3(narration_path)
    total_audio_duration = audio.info.length

    num_scenes = len(images)
    if num_scenes == 0:
        print("❌ No images!")
        return None
    
    duration_per_scene = total_audio_duration / num_scenes
    transition_frames = int(fps * transition_duration)

    temp_video = "temp_video.mp4"
    fourcc = cv2.VideoWriter_fourcc(*'mp4v')
    video = cv2.VideoWriter(temp_video, fourcc, fps, frame_size)

    print(f"🎬 Creating video: {num_scenes} scenes, {total_audio_duration:.1f}s, {duration_per_scene:.1f}s per scene")

    for i, img_path in enumerate(images):
        if not os.path.exists(img_path):
            continue
            
        img = cv2.imread(img_path)
        if img is None:
            continue
            
        if img.shape[2] == 4:
            img = cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)
        img = cv2.resize(img, (int(frame_size[0] * 1.1), int(frame_size[1] * 1.1)))
        
        # Next image for transition
        next_img = None
        if i < len(images) - 1:
            next_path = images[i + 1]
            if os.path.exists(next_path):
                next_img = cv2.imread(next_path)
                if next_img is not None:
                    if next_img.shape[2] == 4:
                        next_img = cv2.cvtColor(next_img, cv2.COLOR_BGRA2BGR)
                    next_img = cv2.resize(next_img, (int(frame_size[0] * 1.1), int(frame_size[1] * 1.1)))

        scene_frames = int(fps * duration_per_scene)
        main_frames = scene_frames - transition_frames if next_img is not None else scene_frames
        
        # Main scene with motion
        for frame_idx in range(main_frames):
            progress = frame_idx / max(main_frames - 1, 1)
            frame = apply_subtle_motion(img, frame_size, progress)
            
            # Branding
            if i == 0 and frame_idx < fps * 2:
                frame = add_text_overlay(frame, "PressBot Weekly Digest", 'top', 0.6)
            elif i == len(images) - 1 and frame_idx > main_frames - fps * 2:
                frame = add_text_overlay(frame, "PressBot - Stay Informed", 'bottom', 0.6)
            
            video.write(frame)
        
        # Crossfade transition
        if next_img is not None:
            for t_idx in range(transition_frames):
                progress = t_idx / transition_frames
                current_end = apply_subtle_motion(img, frame_size, 1.0)
                next_start = apply_subtle_motion(next_img, frame_size, 0.0)
                frame = create_crossfade(current_end, next_start, progress)
                video.write(frame)

        print(f"  ✅ Scene {i+1}/{num_scenes}")

    video.release()
    print("✅ Video track complete")

    if output_path is None:
        output_path = f"weekly_recap_{datetime.date.today()}.mp4"

    try:
        video_stream = ffmpeg.input(temp_video)
        audio_stream = ffmpeg.input(narration_path)
        
        (
            ffmpeg
            .output(
                video_stream, 
                audio_stream, 
                output_path,
                vcodec='libx264',
                acodec='aac',
                audio_bitrate='192k',
                **{
                    'b:v': '8M',
                    'maxrate': '8M',
                    'bufsize': '16M',
                    'pix_fmt': 'yuv420p',
                    'preset': 'slow',
                    'crf': '18',
                    'movflags': '+faststart'
                }
            )
            .overwrite_output()
            .run(capture_stdout=True, capture_stderr=True, quiet=True)
        )
        print(f"🎬 Final video: {output_path}")
    except ffmpeg.Error as e:
        print(f"❌ FFmpeg error: {e.stderr.decode() if e.stderr else str(e)}")
        output_path = temp_video
    finally:
        if os.path.exists(temp_video) and output_path != temp_video:
            try:
                os.remove(temp_video)
            except:
                pass

    return output_path

# ========================
# Workflow
# ========================
class VideoState(dict):
    articles: list
    summary: str
    images: list
    narration: str
    video_path: str

def collect_news(state):
    force = state.get("force_regenerate", False)
    
    print(f"DEBUG: force = {force}")  # Debug line
    
    # Check for recent video (skip only if not forcing)
    potential_video = f"weekly_recap_{datetime.date.today()}.mp4"
    if not force and is_file_recent(potential_video):
        print("✅ Recent video exists (<7 days old)")
        state["video_path"] = potential_video
        state["skip_generation"] = True
        return state
    
    # Clear cache and fetch if forcing
    if force:
        print("🔄 Clearing cache and fetching fresh news from RSS...\n")
        clear_cache()
        state["articles"] = fetch_from_rss(days=7, max_articles=50)
    elif not is_file_recent(SUMMARY_FILE):
        print("🔄 Cache expired, fetching fresh news from RSS...\n")
        state["articles"] = fetch_from_rss(days=7, max_articles=50)
    else:
        print("📦 Using cached data")
        state["articles"] = []
    
    state["skip_generation"] = False
    return state

def should_skip(state):
    return "skip" if state.get("skip_generation") else "continue"

def summarize_news(state):
    if os.path.exists(SUMMARY_FILE) and is_file_recent(SUMMARY_FILE):
        print("📄 Using cached summary")
        with open(SUMMARY_FILE, 'r', encoding='utf-8') as f:
            state["summary"] = f.read()
    else:
        state["summary"] = summarize_articles(state.get("articles", []))
    return state

def generate_images(state):
    first_img = os.path.join(GENERATED_IMAGES_DIR, "scene_0.png")
    if os.path.exists(first_img) and is_file_recent(first_img):
        existing = sorted([
            os.path.join(GENERATED_IMAGES_DIR, f) 
            for f in os.listdir(GENERATED_IMAGES_DIR) 
            if f.startswith("scene_") and f.endswith(".png")
        ])
        state["images"] = existing
        print(f"📦 Using {len(existing)} cached images\n")
    else:
        state["images"] = generate_images_for_summary(state["summary"])
    return state

def generate_audio(state):
    if os.path.exists(NARRATION_FILE) and is_file_recent(NARRATION_FILE):
        print("🎙️ Using cached narration\n")
    else:
        try:
            loop = asyncio.get_event_loop()
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
        
        loop.run_until_complete(generate_tts(state["summary"]))
        print()
    
    state["narration"] = NARRATION_FILE
    return state

def make_video(state):
    state["video_path"] = create_video(
        state["summary"], state["images"], state["narration"]
    )
    return state

# ========================
# LangGraph
# ========================
workflow = StateGraph(VideoState)
workflow.add_node("collect_news", collect_news)
workflow.add_node("summarize_news", summarize_news)
workflow.add_node("generate_images", generate_images)
workflow.add_node("generate_audio", generate_audio)
workflow.add_node("make_video", make_video)

workflow.add_conditional_edges(
    "collect_news",
    should_skip,
    {"skip": END, "continue": "summarize_news"}
)

workflow.add_edge("summarize_news", "generate_images")
workflow.add_edge("generate_images", "generate_audio")
workflow.add_edge("generate_audio", "make_video")
workflow.add_edge("make_video", END)

workflow.set_entry_point("collect_news")
app = workflow.compile()

if __name__ == "__main__":
    import sys
    
    force_regen = "--force" in sys.argv or "-f" in sys.argv
    
    if force_regen:
        print("🔄 FORCE REGENERATION MODE\n")
    
    final_state = app.invoke(VideoState(force_regenerate=force_regen))
    
    print("\n" + "="*60)
    print("✅ COMPLETE:", final_state.get("video_path", "No video"))
    print("="*60)