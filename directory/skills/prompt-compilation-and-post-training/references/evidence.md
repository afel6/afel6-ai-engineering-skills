# Published figures behind each rung

Reference for prompt-compilation-and-post-training. These are the sources' figures, not a promise for your task.

## Rung 1: prompt compilation (DSPy, GEPA)

- GEPA stands for Genetic-Pareto. Source: "GEPA: Reflective Prompt Evolution Can Outperform Reinforcement Learning", Agrawal and others, 2025, arXiv:2507.19457.
- GEPA paper (author self-eval): across six tasks GEPA beats GRPO by 6 percent on average and by up to 20 percent, while using up to 35 times fewer rollouts. It beats the prompt optimizer MIPROv2 by over 10 percent, including 12 percent better accuracy on AIME-2025.
- GEPA paper abstract: RL methods "like Group Relative Policy Optimization (GRPO), which often require thousands of rollouts to learn new tasks".
- DSPy documentation: GEPA is a reflective optimizer that adaptively evolves textual components such as prompts. It takes scalar scores from the metric and text feedback saying why a result got its score, reflects on that feedback, and proposes high-performing prompts in very few rollouts.
- DSPy documentation, Shopify report (vendor claim): a single-prompt GPT-5 task converted to DSPy, moved to a small Qwen model and optimized with GEPA gave a solution about 75 times cheaper and about 2 times more reliable.
- DSPy documentation walkthrough (vendor self-eval): a small model rose from 78.1 percent to 90.1 percent after GEPA, beating an unoptimized frontier model at 82.4 percent.

## Rung 2: LoRA

- Source: "LoRA: Low-Rank Adaptation of Large Language Models", Hu and others, 2021, arXiv:2106.09685.
- LoRA paper (author self-eval): for GPT-3 with 175 billion parameters, LoRA cuts trainable parameters by 10,000 times and GPU memory by 3 times against full fine-tuning, with no additional inference latency once the adapter is merged.

## Rung 3: RLVR with GRPO

- GRPO (Group Relative Policy Optimization) was introduced in "DeepSeekMath: Pushing the Limits of Mathematical Reasoning in Open Language Models", Shao and others, 2024, arXiv:2402.03300.
- It samples a group of outputs per prompt, scores each, and uses each reward's distance from the group mean, divided by the group's standard deviation, as its advantage, with no critic model (TRL GRPO documentation).
- RLVR means the reward is computed exactly by a verifier (unit tests, exact match, format check), not by a learned reward model.
- Cost: see the "thousands of rollouts" quote above (arXiv:2507.19457).
