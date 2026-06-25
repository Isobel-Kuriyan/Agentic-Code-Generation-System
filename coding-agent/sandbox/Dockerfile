FROM python:3.12-slim

#Create a non-root user inside the container
RUN useradd -m -u 1000 agentuser

WORKDIR /workspace

USER agentuser

CMD ["python","/workspace/__agent_script.py"]

