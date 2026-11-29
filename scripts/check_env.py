import torch
import ultralytics

print("Ultralytics version:", ultralytics.__version__)
print("Torch version:", torch.__version__)
print("CUDA available:", torch.cuda.is_available())
if torch.cuda.is_available():
    print("GPU:", torch.cuda.get_device_name(0))

from ultralytics import YOLO
model = YOLO("yolo26n.pt")
print("YOLO26 loaded OK, classes in pretrained model:", len(model.names))