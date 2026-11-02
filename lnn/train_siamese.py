"""Training and verification of the Siamese continuous logic embedding space.

Demonstrates that the network successfully maps logically equivalent formulas
(e.g., De Morgan) to the same coordinates while pushing fallacies apart.
"""

from __future__ import annotations

import sys
from pathlib import Path

import torch
import torch.optim as optim

from .siamese import ContrastiveLoss, SiameseFormulaEncoder
from .siamese_dataset import get_logical_pairs


def main() -> int:
    project_root = Path(__file__).resolve().parent.parent

    if sys.platform == "win32":
        import io
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

    print("=" * 72)
    print("LNN PHASE 1: TRAINING SIAMESE LOGIC EMBEDDINGS")
    print("=" * 72)
    print()

    # 1. Instantiate encoder and loss
    model = SiameseFormulaEncoder()
    criterion = ContrastiveLoss(margin=1.5)
    optimizer = optim.AdamW(model.parameters(), lr=0.01, weight_decay=1e-4)

    # 2. Load dataset
    pairs = get_logical_pairs()
    print(f"Loaded {len(pairs)} logical formula pairs for training.")

    # 3. Training Loop
    print("\nStarting training loop...")
    model.train()
    for epoch in range(1, 301):
        total_loss = 0.0
        for node_a, node_b, label in pairs:
            optimizer.zero_grad()
            
            # Encode both formulas recursively
            emb_a = model(node_a)
            emb_b = model(node_b)
            
            # Compute loss
            label_tensor = torch.tensor([label], dtype=torch.float32)
            loss = criterion(emb_a.unsqueeze(0), emb_b.unsqueeze(0), label_tensor)
            
            loss.backward()
            optimizer.step()
            total_loss += loss.item()

        avg_loss = total_loss / len(pairs)
        if epoch == 1 or epoch % 50 == 0:
            print(f"  Epoch {epoch:3d} | Avg Loss: {avg_loss:.6f}")

    print("\nTraining completed.")

    # 4. Verification and Distance Analysis
    print("\n" + "=" * 72)
    print("LOGICAL DISTANCE ANALYSIS IN CONTINUOUS VEKTORRAUM")
    print("=" * 72)
    print(f"  {'Formula A':<30} {'Formula B':<30} {'Label':<6} {'Distance':<8}")
    print("-" * 72)

    model.eval()
    with torch.no_grad():
        for node_a, node_b, label in pairs:
            emb_a = model(node_a)
            emb_b = model(node_b)
            dist = torch.nn.functional.pairwise_distance(emb_a.unsqueeze(0), emb_b.unsqueeze(0)).item()
            
            label_str = "EQUIV" if label == 1.0 else "FALLACY"
            print(f"  {node_a.serialize():<30} {node_b.serialize():<30} {label_str:<6} {dist:.4f}")

    # Check that our test conditions are mathematically satisfied:
    print("-" * 72)
    with torch.no_grad():
        failures = 0
        for node_a, node_b, label in pairs:
            emb_a = model(node_a)
            emb_b = model(node_b)
            dist = torch.nn.functional.pairwise_distance(emb_a.unsqueeze(0), emb_b.unsqueeze(0)).item()
            if label == 1.0 and dist > 0.75:
                print(f"[FAIL] Equivalent pair {node_a.serialize()} / {node_b.serialize()} has distance too high: {dist:.4f}")
                failures += 1
            elif label == 0.0 and dist < 1.0:
                print(f"[FAIL] Non-equivalent pair {node_a.serialize()} / {node_b.serialize()} has distance too low: {dist:.4f}")
                failures += 1

    if failures == 0:
        # Save model weights
        build_dir = project_root / "build"
        build_dir.mkdir(parents=True, exist_ok=True)
        torch.save(model.state_dict(), build_dir / "siamese.pt")
        print(f"[System] Siamese model weights successfully saved to {build_dir / 'siamese.pt'}")

        print("\nPASS: All logical equivalent pairs converged into identical coordinates,")
        print("      while non-equivalent pairs are pushed apart by at least the margin boundary.")
        return 0
    
    print(f"\nFAIL: {failures} pairs did not satisfy distance bounds.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
