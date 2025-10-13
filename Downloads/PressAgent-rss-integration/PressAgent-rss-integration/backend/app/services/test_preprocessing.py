from preprocessing import preprocess_text, preprocess_news_item

# Sample texts
sample_arabic = "هذا نص عربي من أجل الاختبار. زيارة https://example.com"
sample_english = "This is a test text in English. Visit https://example.com"
sample_french = "Ceci est un texte français pour test. Visitez https://example.com"

# Test single texts
print("Arabic:", preprocess_text(sample_arabic))
print("English:", preprocess_text(sample_english))
print("French:", preprocess_text(sample_french))

# Test preprocessing a news item
news_item = {
    "title": "هذا عنوان عربي",
    "description": "وصف بالعربية مع رابط https://example.com"
}

processed_item = preprocess_news_item(news_item)
print("Processed news item:", processed_item)
