from io import BytesIO

from docx import Document
from pypdf import PdfReader


class CVService:
    SUPPORTED_EXTENSIONS = {"pdf", "docx", "txt"}
    MAX_TEXT_LENGTH = 30000

    def extract_text(self, attachment):
        filename = attachment.original_filename.lower()
        extension = filename.rsplit(".", 1)[-1]
        if extension not in self.SUPPORTED_EXTENSIONS:
            return ""

        attachment.file.open("rb")
        try:
            content = attachment.file.read()
        finally:
            attachment.file.close()

        if extension == "pdf":
            reader = PdfReader(BytesIO(content))
            text = "\n".join(
                page.extract_text() or ""
                for page in reader.pages
            )
        elif extension == "docx":
            document = Document(BytesIO(content))
            text = "\n".join(
                paragraph.text
                for paragraph in document.paragraphs
            )
        else:
            text = content.decode("utf-8", errors="replace")

        return text[: self.MAX_TEXT_LENGTH]
