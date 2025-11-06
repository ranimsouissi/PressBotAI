import os
from video_recap_agentic import create_video_opencv

# Load your cached summary (the same text you used for narration.mp3)
summary_text = """Scene 1: Example headline 1
Scene 2: Example headline 2
Scene 3: Example headline 3"""

# Collect your existing images
images_folder = "generated_images"
images = sorted([os.path.join(images_folder, f) for f in os.listdir(images_folder) if f.endswith(".png")])

# Use your existing narration
narration_path = "narration.mp3"

# Output video path
output_path = "weekly_recap_from_cache.mp4"

# Create video
create_video_opencv(summary_text, images, narration_path, output_path)

print("🎬 Video created from cached data:", output_path)
