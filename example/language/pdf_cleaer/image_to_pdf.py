import os
from PIL import Image
from fpdf import FPDF

from auto_everything.image_ import Image as Super_Image
super_image = Super_Image()

folder_path = "./output_2/"
a_list = os.listdir(folder_path)
print(a_list[0])
print(a_list[-1])
a_list.sort(key=lambda name: int(name[:-4]))
print(a_list[0])
print(a_list[-1])

os.system(f"rm -fr {folder_path}_*")
os.system(f"rm -fr {folder_path}*.jpg")

pdf = FPDF()
for index, img_file in enumerate(a_list):
    page_width = pdf.w
    page_height = pdf.h

    an_image = super_image.read_image_from_file(folder_path+img_file)
    #white_and_black = an_image.copy().to_white_and_black(threshold=200)
    white_and_black = an_image.to_greyscale()
    white_and_black.save_image_to_file_path(folder_path+"_"+img_file+".png")

    # size get increased after convert to jpg

    pdf.add_page()
    pdf.image(folder_path+"_"+img_file+".png", x=0, y=0, w=page_width)

    print(index)

pdf.output("output.pdf")
