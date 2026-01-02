import pypdf
import os

pdf_path = r"c:\Users\admin\Documents\Aithon.ai\backend\static\docs\1767329478_Shruti_Ahuja_AI_ML_Data_Scientist_Resume.pdf"

def extract_text_from_pdf(pdf_path: str) -> str:
    print(f"Extracting text from: {pdf_path}")
    text = ""
    try:
        with open(pdf_path, "rb") as f:
            reader = pypdf.PdfReader(f)
            for page in reader.pages:
                text += page.extract_text() + "\n"
        return text.strip()
    except Exception as e:
        print(f"PDF Extraction error: {str(e)}")
        return f"Error extracting text: {str(e)}"

text = extract_text_from_pdf(pdf_path)
print(f"Extracted text length: {len(text)}")
print("First 500 characters:")
print(text[:500])
