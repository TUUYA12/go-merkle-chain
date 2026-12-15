package main

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"net/http"
	"sync"
	"time"
)

type Document struct {
	Name    string `json:"name"`
	Content string `json:"content"`
}

type Block struct {
	Index      int    `json:"index"`
	Timestamp  string `json:"timestamp"`
	MerkleRoot string `json:"merkle_root"`
	PrevHash   string `json:"prev_hash"`
	Hash       string `json:"hash"`
}

var (
	blockchain []Block
	mu         sync.Mutex
)

func calculateHash(data string) string {
	hash := sha256.Sum256([]byte(data))
	return hex.EncodeToString(hash[:])
}

func buildMerkleRoot(docs []Document) string {
	if len(docs) == 0 {
		return calculateHash("empty")
	}
	var hashes []string
	for _, doc := range docs {
		hashes = append(hashes, calculateHash(doc.Name+":"+doc.Content))
	}
	for len(hashes) > 1 {
		var nextLevel []string
		for i := 0; i < len(hashes); i += 2 {
			if i+1 < len(hashes) {
				nextLevel = append(nextLevel, calculateHash(hashes[i]+hashes[i+1]))
			} else {
				nextLevel = append(nextLevel, calculateHash(hashes[i]+hashes[i]))
			}
		}
		hashes = nextLevel
	}
	return hashes[0]
}

// Эндпоинт 1: записать текущие документы в блокчейн
func commitHandler(w http.ResponseWriter, r *http.Request) {
	var docs []Document
	if err := json.NewDecoder(r.Body).Decode(&docs); err != nil {
		http.Error(w, err.Error(), http.StatusBadRequest)
		return
	}

	mu.Lock()
	defer mu.Unlock()

	prevBlock := blockchain[len(blockchain)-1]
	timestamp := time.Now().Format("2006-01-02 15:04:05")
	merkleRoot := buildMerkleRoot(docs)
	blockData := fmt.Sprintf("%d|%s|%s|%s", prevBlock.Index+1, timestamp, merkleRoot, prevBlock.Hash)

	newBlock := Block{
		Index:      prevBlock.Index + 1,
		Timestamp:  timestamp,
		MerkleRoot: merkleRoot,
		PrevHash:   prevBlock.Hash,
		Hash:       calculateHash(blockData),
	}
	blockchain = append(blockchain, newBlock)

	fmt.Printf("[БЛОК #%d ЗАПИСАН] MerkleRoot: %s\n", newBlock.Index, newBlock.MerkleRoot)

	w.Header().Set("Content-Type", "application/json")
	json.NewEncoder(w).Encode(newBlock)
}

// Эндпоинт 2: проверить, не изменились ли документы с последней записи
func verifyHandler(w http.ResponseWriter, r *http.Request) {
	var docs []Document
	if err := json.NewDecoder(r.Body).Decode(&docs); err != nil {
		http.Error(w, err.Error(), http.StatusBadRequest)
		return
	}

	mu.Lock()
	lastBlock := blockchain[len(blockchain)-1]
	mu.Unlock()

	currentRoot := buildMerkleRoot(docs)
	isValid := (currentRoot == lastBlock.MerkleRoot)

	w.Header().Set("Content-Type", "application/json")
	json.NewEncoder(w).Encode(map[string]any{
		"valid":         isValid,
		"block_index":   lastBlock.Index,
		"expected_root": lastBlock.MerkleRoot,
		"actual_root":   currentRoot,
	})
}

func main() {
	// Создаём стартовый нулевой блок
	genesis := Block{
		Index:      0,
		Timestamp:  time.Now().Format("2006-01-02 15:04:05"),
		MerkleRoot: calculateHash("genesis"),
		PrevHash:   "0000000000000000",
		Hash:       calculateHash("0|genesis"),
	}
	blockchain = append(blockchain, genesis)

	http.HandleFunc("/commit", commitHandler)
	http.HandleFunc("/verify", verifyHandler)

	fmt.Println("🛡️ Go-Блокчейн сервер запущен на http://127.0.0.1:8080")
	http.ListenAndServe(":8080", nil)

}
