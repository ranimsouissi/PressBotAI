from farasa.segmenter import FarasaSegmenter

# Initialize Farasa (interactive=False avoids extra prompts)
farasa = FarasaSegmenter(interactive=False)

sample_text = "هذا نص عربي من أجل الاختبار"
segmented_text = farasa.segment(sample_text)

print("Original:", sample_text)
print("Segmented:", segmented_text)
