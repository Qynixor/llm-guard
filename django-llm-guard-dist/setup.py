from setuptools import setup, find_packages

with open("README.md", "r", encoding="utf-8") as fh:
    long_description = fh.read()

setup(
    name="django-llm-guard",
    version="1.0.0",
    author="Your Name",
    author_email="kcollino39@email.com",
    description="Never exceed your AI budget again.",
    long_description=long_description,
    long_description_content_type="text/markdown",
    packages=find_packages(exclude=["demo_project"]),
    include_package_data=True,
    python_requires='>=3.8',
    install_requires=[
        'Django>=3.2',
        'requests>=2.25.0',
    ],
) 
