# reporter.py
import os
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.lib import colors
import logging
import time

# Use the same logging configuration as file_analyzer
# Assuming file_analyzer.py has already set up the handlers and formatters
logger = logging.getLogger(__name__)
# Set a level specific to reporter if needed, otherwise it inherits from root/file_analyzer
# logger.setLevel(logging.DEBUG) # Example: Set to DEBUG for detailed reporter logs


def generate_analysis_report_pdf(analyzed_data, duplicates_map, output_filename, progress_callback=None):
    """
    Generates a PDF report summarizing the file analysis results and duplicate files.

    Args:
        analyzed_data (dict): A dictionary where keys are file paths and values
                              are the analysis results for each file.
        duplicates_map (dict): A dictionary where keys are file hashes and values
                               are lists of file paths with that hash (duplicates).
        output_filename (str): The full path where the PDF report will be saved.
        progress_callback (function, optional): A callback function to update
                                                progress messages. Defaults to None.
    Returns:
        str: The path to the generated PDF file if successful, None otherwise.
    """
    if progress_callback:
        progress_callback("Starting PDF report generation...")

    logger.info(f"Starting PDF report generation: {output_filename}")

    try:
        doc = SimpleDocTemplate(output_filename, pagesize=letter)
        styles = getSampleStyleSheet()
        story = []

        # Define custom styles if needed
        heading1_style = styles['h1']
        heading2_style = styles['h2']
        normal_style = styles['Normal']
        # Style for code/paths
        code_style = ParagraphStyle(
            name='Code',
            parent=styles['Normal'],
            fontName='Courier', # Use a monospace font for code/paths
            fontSize=8,
            leading=9,
            spaceAfter=0,
            spaceBefore=0,
            wordWrap='CJK', # Allow wrapping for long paths
        )


        # --- Title Page ---
        story.append(Paragraph("AI File Analysis Report", heading1_style))
        story.append(Spacer(1, 0.2*inch))
        story.append(Paragraph(f"Generated on: {time.strftime('%Y-%m-%d %H:%M:%S')}", normal_style))
        story.append(Spacer(1, 0.5*inch))
        story.append(Paragraph("Summary of analyzed files and detected duplicates.", normal_style))
        story.append(PageBreak())

        if progress_callback:
            progress_callback("Adding analysis summary...")


        # --- Analysis Summary Section ---
        story.append(Paragraph("Analysis Summary", heading1_style))
        story.append(Spacer(1, 0.2*inch))

        if not analyzed_data:
            story.append(Paragraph("No files were analyzed.", normal_style))
        else:
            # Count files by status and category
            status_counts = {}
            category_counts = {}
            total_files = len(analyzed_data)

            for file_path, result in analyzed_data.items():
                status = result.get('status', 'unknown')
                category = result.get('suggested_category', 'misc')

                status_counts[status] = status_counts.get(status, 0) + 1
                category_counts[category] = category_counts.get(category, 0) + 1

            story.append(Paragraph(f"Total files scanned: {total_files}", normal_style))
            story.append(Spacer(1, 0.1*inch))

            story.append(Paragraph("File Status Counts:", heading2_style))
            for status, count in status_counts.items():
                story.append(Paragraph(f"- {status.capitalize()}: {count}", normal_style))
            story.append(Spacer(1, 0.1*inch))

            story.append(Paragraph("Suggested Category Counts:", heading2_style))
            # Sort categories alphabetically for consistent reporting
            for category, count in sorted(category_counts.items()):
                story.append(Paragraph(f"- {category}: {count}", normal_style))
            story.append(Spacer(1, 0.2*inch))

        story.append(PageBreak())

        if progress_callback:
            progress_callback("Adding detailed analysis results...")

        # --- Detailed Analysis Results Section ---
        story.append(Paragraph("Detailed Analysis Results", heading1_style))
        story.append(Spacer(1, 0.2*inch))

        if not analyzed_data:
            story.append(Paragraph("No detailed analysis results to display.", normal_style))
        else:
            # Create a table for detailed results
            # Columns: File Path, Status, Purpose, Confidence, Category, Project Info, Suggested Path, Duplicates
            # Adjust column widths based on page size (letter: 8.5 x 11 inches)
            # Effective width is around 6.5 inches (8.5 - 1 inch margins on each side)
            # Col Widths: Path (2.5), Status (0.5), Purpose (1), Confidence (0.7), Category (1), Project (1), Suggested (2.5), Duplicates (0.5) - Total ~9.7 - Need to adjust
            # Let's try relative widths or smaller absolute widths
            col_widths = [2*inch, 0.5*inch, 1*inch, 0.7*inch, 1*inch, 1*inch, 2*inch, 0.5*inch] # Total 8.7 inch - Still too wide

            # Let's try relative widths based on a total width (e.g., 7 inches)
            total_width = 7.5 * inch
            col_widths = [
                total_width * 0.25, # File Path (25%)
                total_width * 0.08, # Status (8%)
                total_width * 0.12, # Purpose (12%)
                total_width * 0.08, # Confidence (8%)
                total_width * 0.12, # Category (12%)
                total_width * 0.12, # Project Info (12%)
                total_width * 0.20, # Suggested Path (20%)
                total_width * 0.03, # Duplicates (3%) - Just 'Yes'/'No'
            ] # Total 100% of 7.5 inch = 7.5 inch - Fits within margins

            data = [
                ["File Path", "Status", "Purpose", "Confidence", "Category", "Project Info", "Suggested Path", "Dup"]
            ]

            # Sort files by path for consistent reporting
            sorted_file_paths = sorted(analyzed_data.keys())

            for i, file_path in enumerate(sorted_file_paths):
                if progress_callback:
                    # Update progress periodically, e.g., every 50 files
                    if (i + 1) % 50 == 0 or (i + 1) == len(sorted_file_paths):
                        progress_callback(f"Adding file {i+1}/{len(sorted_file_paths)} to report...")

                result = analyzed_data[file_path]
                project_root, project_type = result.get('project_info', (None, None))
                project_display = f"{project_type} ({os.path.basename(project_root)})" if project_root else "None"
                duplicate_status = "Yes" if result.get('is_duplicate') else "No"

                # Use Paragraphs with the code_style for paths and potentially long text fields
                data.append([
                    Paragraph(file_path, code_style), # Use code_style for file path
                    result.get('status', 'N/A').capitalize(),
                    Paragraph(result.get('purpose', 'N/A'), normal_style),
                    result.get('confidence', 'N/A'),
                    result.get('suggested_category', 'N/A'),
                    Paragraph(project_display, normal_style),
                    Paragraph(result.get('suggested_path', 'N/A'), code_style), # Use code_style for suggested path
                    duplicate_status
                ])
                # Add details as sub-rows if needed, or just include in the main row purpose/details
                # For simplicity, details are usually included in the purpose/details text in the UI,
                # but could be added here if required. Let's keep it simple for the table.


            table = Table(data, colWidths=col_widths)

            # Add style to the table
            style = TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 9),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                ('BACKGROUND', (0, 1), (-1, -1), colors.beige), # Alternating row color example
                ('GRID', (0, 0), (-1, -1), 1, colors.black),
                ('BOX', (0, 0), (-1, -1), 1, colors.black),
                ('VALIGN', (0, 0), (-1, -1), 'TOP'), # Align content to top
            ])
            # Apply alternating row colors
            for i in range(1, len(data)):
                if i % 2 == 0:
                    style.add('BACKGROUND', (0, i), (-1, i), colors.beige)
                else:
                    style.add('BACKGROUND', (0, i), (-1, i), colors.white)


            table.setStyle(style)
            story.append(table)
            story.append(PageBreak())


        if progress_callback:
            progress_callback("Adding duplicate files summary...")

        # --- Duplicate Files Section ---
        story.append(Paragraph("Duplicate Files Summary", heading1_style))
        story.append(Spacer(1, 0.2*inch))

        # Filter for groups with more than one file
        duplicate_groups_to_show = {h: paths for h, paths in duplicates_map.items() if len(paths) > 1}

        if not duplicate_groups_to_show:
            story.append(Paragraph("No duplicate file groups found.", normal_style))
        else:
            story.append(Paragraph(f"Found {len(duplicate_groups_to_show)} group(s) of duplicate files.", normal_style))
            story.append(Spacer(1, 0.1*inch))

            # Sort duplicate groups by hash for consistent reporting
            sorted_hashes = sorted(duplicate_groups_to_show.keys())

            for i, file_hash in enumerate(sorted_hashes):
                if progress_callback:
                    # Update progress periodically
                    if (i + 1) % 10 == 0 or (i + 1) == len(sorted_hashes):
                        progress_callback(f"Adding duplicate group {i+1}/{len(sorted_hashes)} to report...")

                paths = duplicate_groups_to_show[file_hash]
                story.append(Paragraph(f"Duplicate Group (Hash: {file_hash[:8]}...) - {len(paths)} files", heading2_style))
                story.append(Spacer(1, 0.05*inch))
                # List the files in the group
                for path in sorted(paths): # Sort paths within the group
                    story.append(Paragraph(f"- {path}", code_style)) # Use code_style for file paths
                story.append(Spacer(1, 0.15*inch)) # Space after each group

        # --- Build the PDF ---
        if progress_callback:
            progress_callback("Building PDF document...")
        doc.build(story)

        logger.info("PDF report generated successfully.")
        if progress_callback:
            progress_callback("PDF report generation complete.")

        return output_filename # Return the path to the generated file

    except Exception as e:
        logger.exception(f"Error generating PDF report: {e}")
        if progress_callback:
            progress_callback(f"Error generating PDF report: {e}")
        return None

# Example Usage (for testing the function directly)
if __name__ == "__main__":
    print("This is a module file and is not intended to be run directly.")
    print("Please run main.py to start the application.")
    # Example dummy data (replace with actual data from analysis)
    # dummy_analyzed_data = {
    #     "C:\\path\\to\\file1.txt": {"status": "scanned", "purpose": "Text Document", "confidence": "High", "suggested_category": "documents", "project_info": (None, None), "suggested_path": "OrganizedFiles\\Documents\\file1.txt", "is_duplicate": False, "file_hash": "abc123...", "other_duplicates": []},
    #     "C:\\path\\to\\project\\main.py": {"status": "scanned", "purpose": "Python Script", "confidence": "Very High", "suggested_category": "project_script", "project_info": ("C:\\path\\to\\project", "Project"), "suggested_path": "Within Project at C:\\path\\to\\project (main.py)", "is_duplicate": False, "file_hash": "def456...", "other_duplicates": []},
    #     "C:\\path\\to\\duplicate\\copy_of_file1.txt": {"status": "scanned", "purpose": "Text Document", "confidence": "High", "suggested_category": "documents", "project_info": (None, None), "suggested_path": "OrganizedFiles\\Documents\\copy_of_file1.txt", "is_duplicate": True, "file_hash": "abc123...", "other_duplicates": ["C:\\path\\to\\file1.txt"]},
    # }
    # dummy_duplicates_map = {
    #     "abc123...": ["C:\\path\\to\\file1.txt", "C:\\path\\to\\duplicate\\copy_of_file1.txt"],
    #     "def456...": ["C:\\path\\to\\project\\main.py"],
    # }
    # dummy_output_file = "analysis_report_test.pdf"

    # print(f"Generating a dummy PDF report: {dummy_output_file}")

    # # Define a simple callback for testing
    # def test_progress_callback(message):
    #      print(f"Report Progress: {message}")

    # generated_file = generate_analysis_report_pdf(dummy_analyzed_data, dummy_duplicates_map, dummy_output_file, test_progress_callback)

    # if generated_file:
    #     print(f"Dummy report generated successfully at: {generated_file}")
    # else:
    #     print("Failed to generate dummy report.")


