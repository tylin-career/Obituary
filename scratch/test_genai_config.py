from google.genai import types

def inspect_config():
    fields = types.GenerateImagesConfig.model_fields.keys()
    print("GenerateImagesConfig fields:", list(fields))

if __name__ == "__main__":
    inspect_config()
