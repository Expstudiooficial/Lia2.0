"""Idiomatic C, C++, Rust, Go, and TypeScript starter & algorithm generators.

Pure Python stdlib (100% NTOC/PI). Generated code is returned as text and
never executed here.
"""

from __future__ import annotations

import re
from .deliberation import Answer

LANG_PATTERNS = [
    ("cpp", r"\bc\+\+|\bcpp\b"),
    ("rust", r"\brust\b"),
    ("golang", r"\bgo(?:lang)?\b"),
    ("typescript", r"\btypescript\b"),
    ("c", r"\bin c\b|\bc (?:program|code|function|script|example|snippet|starter)\b"),
]

FENCE = {
    "c": "c",
    "cpp": "cpp",
    "rust": "rust",
    "golang": "go",
    "typescript": "ts",
}

SNIPPETS: dict[str, dict[str, tuple[str, str]]] = {
    "c": {
        "prime": (
            """#include <stdbool.h>
#include <stdio.h>

bool is_prime(long long n) {
    if (n < 2) return false;
    for (long long d = 2; d * d <= n; d++) {
        if (n % d == 0) return false;
    }
    return true;
}

int main(void) {
    long long n = 29;
    printf("%lld -> %s\\n", n, is_prime(n) ? "prime" : "not prime");
    return 0;
}""",
            "Checks primality in O(sqrt(n)) time using standard C11 headers.",
        ),
        "fibonacci": (
            """#include <stdio.h>

long long fibonacci(int n) {
    long long a = 0, b = 1;
    for (int i = 0; i < n; i++) {
        long long next = a + b;
        a = b;
        b = next;
    }
    return a;
}

int main(void) {
    for (int i = 0; i < 10; i++) {
        printf("%lld ", fibonacci(i));
    }
    printf("\\n");
    return 0;
}""",
            "Iterative Fibonacci in O(n) time and O(1) memory.",
        ),
        "binary_search": (
            """#include <stdio.h>

int binary_search(const int *arr, int n, int target) {
    int lo = 0, hi = n - 1;
    while (lo <= hi) {
        int mid = lo + (hi - lo) / 2;
        if (arr[mid] == target) return mid;
        if (arr[mid] < target) lo = mid + 1;
        else hi = mid - 1;
    }
    return -1;
}

int main(void) {
    int nums[] = {2, 5, 8, 12, 16, 23, 38};
    printf("index=%d\\n", binary_search(nums, 7, 16));
    return 0;
}""",
            "Overflow-safe binary search on a sorted C array.",
        ),
        "fizzbuzz": (
            """#include <stdio.h>

int main(void) {
    for (int i = 1; i <= 100; i++) {
        if (i % 15 == 0) puts("FizzBuzz");
        else if (i % 3 == 0) puts("Fizz");
        else if (i % 5 == 0) puts("Buzz");
        else printf("%d\\n", i);
    }
    return 0;
}""",
            "Classic FizzBuzz from 1 to 100 in C.",
        ),
        "factorial": (
            """#include <stdio.h>

unsigned long long factorial(unsigned int n) {
    unsigned long long res = 1;
    for (unsigned int i = 2; i <= n; i++) res *= i;
    return res;
}

int main(void) {
    printf("10! = %llu\\n", factorial(10));
    return 0;
}""",
            "Iterative factorial in C (safe up to 20! in 64-bit unsigned int).",
        ),
        "hello": (
            """#include <stdio.h>

int main(void) {
    printf("Hello from C!\\n");
    return 0;
}""",
            "Minimal C starter program. Compile with `cc -O2 main.c -o app`.",
        ),
        "palindrome": (
            """#include <ctype.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>

bool is_palindrome(const char *s) {
    size_t i = 0, j = strlen(s);
    while (i < j) {
        while (i < j && !isalnum((unsigned char)s[i])) i++;
        while (i < j && !isalnum((unsigned char)s[j - 1])) j--;
        if (i < j && tolower((unsigned char)s[i]) != tolower((unsigned char)s[j - 1])) return false;
        if (i < j) { i++; j--; }
    }
    return true;
}

int main(void) {
    printf("%s\\n", is_palindrome("Racecar") ? "true" : "false");
    return 0;
}""",
            "Case-insensitive palindrome check ignoring punctuation in C.",
        ),
        "cli": (
            """#include <stdio.h>

int main(int argc, char **argv) {
    const char *name = (argc > 1) ? argv[1] : "world";
    printf("Hello, %s!\\n", name);
    return 0;
}""",
            "Minimal command-line argument reader in C using `argc` / `argv`.",
        ),
        "file": (
            """#include <stdio.h>

int main(int argc, char **argv) {
    if (argc < 2) { fprintf(stderr, "Usage: %s <file>\\n", argv[0]); return 1; }
    FILE *fp = fopen(argv[1], "r");
    if (!fp) { perror("fopen"); return 1; }
    char line[512];
    size_t count = 0;
    while (fgets(line, sizeof(line), fp)) count++;
    fclose(fp);
    printf("%zu lines\\n", count);
    return 0;
}""",
            "Counts lines in a file safely with `fgets` in C.",
        ),
        "struct": (
            """#include <stdio.h>

typedef struct {
    const char *name;
    int score;
} Player;

int main(void) {
    Player p = {"Alex", 100};
    printf("%s: %d\\n", p.name, p.score);
    return 0;
}""",
            "Basic `typedef struct` record example in C.",
        ),
    },
    "cpp": {
        "prime": (
            """#include <iostream>

bool is_prime(long long n) {
    if (n < 2) return false;
    for (long long d = 2; d * d <= n; ++d) {
        if (n % d == 0) return false;
    }
    return true;
}

int main() {
    long long n = 29;
    std::cout << n << " -> " << (is_prime(n) ? "prime" : "not prime") << '\\n';
    return 0;
}""",
            "C++17 primality check in O(sqrt(n)) time.",
        ),
        "fibonacci": (
            """#include <iostream>

long long fibonacci(int n) {
    long long a = 0, b = 1;
    for (int i = 0; i < n; ++i) {
        long long next = a + b;
        a = b;
        b = next;
    }
    return a;
}

int main() {
    for (int i = 0; i < 10; ++i) {
        std::cout << fibonacci(i) << ' ';
    }
    std::cout << '\\n';
    return 0;
}""",
            "Iterative C++ Fibonacci sequence generator.",
        ),
        "binary_search": (
            """#include <iostream>
#include <vector>

int binary_search(const std::vector<int>& arr, int target) {
    int lo = 0, hi = static_cast<int>(arr.size()) - 1;
    while (lo <= hi) {
        int mid = lo + (hi - lo) / 2;
        if (arr[mid] == target) return mid;
        if (arr[mid] < target) lo = mid + 1;
        else hi = mid - 1;
    }
    return -1;
}

int main() {
    std::vector<int> nums{2, 5, 8, 12, 16, 23, 38};
    std::cout << "index=" << binary_search(nums, 16) << '\\n';
    return 0;
}""",
            "Overflow-safe binary search over `std::vector<int>`.",
        ),
        "fizzbuzz": (
            """#include <iostream>

int main() {
    for (int i = 1; i <= 100; ++i) {
        if (i % 15 == 0) std::cout << "FizzBuzz\\n";
        else if (i % 3 == 0) std::cout << "Fizz\\n";
        else if (i % 5 == 0) std::cout << "Buzz\\n";
        else std::cout << i << '\\n';
    }
    return 0;
}""",
            "FizzBuzz from 1 to 100 in modern C++.",
        ),
        "factorial": (
            """#include <iostream>

unsigned long long factorial(unsigned int n) {
    unsigned long long res = 1;
    for (unsigned int i = 2; i <= n; ++i) res *= i;
    return res;
}

int main() {
    std::cout << "10! = " << factorial(10) << '\\n';
    return 0;
}""",
            "Iterative factorial in C++ (fits up to 20! in 64-bit unsigned int).",
        ),
        "sort": (
            """#include <algorithm>
#include <iostream>
#include <vector>

int main() {
    std::vector<int> nums{42, 7, 19, 3, 25};
    std::sort(nums.begin(), nums.end());
    for (int x : nums) std::cout << x << ' ';
    std::cout << '\\n';
    return 0;
}""",
            "Sorts a `std::vector<int>` using `std::sort` in O(n log n).",
        ),
        "hello": (
            """#include <iostream>

int main() {
    std::cout << "Hello from C++!\\n";
    return 0;
}""",
            "Minimal C++17 starter. Compile with `g++ -std=c++17 -O2 main.cpp -o app`.",
        ),
        "palindrome": (
            """#include <cctype>
#include <iostream>
#include <string>

bool is_palindrome(const std::string& s) {
    size_t i = 0, j = s.size();
    while (i < j) {
        while (i < j && !std::isalnum(static_cast<unsigned char>(s[i]))) ++i;
        while (i < j && !std::isalnum(static_cast<unsigned char>(s[j - 1]))) --j;
        if (i < j && std::tolower(static_cast<unsigned char>(s[i])) != std::tolower(static_cast<unsigned char>(s[j - 1]))) return false;
        if (i < j) { ++i; --j; }
    }
    return true;
}

int main() {
    std::cout << std::boolalpha << is_palindrome("Racecar") << '\\n';
    return 0;
}""",
            "Case-insensitive palindrome check in C++17.",
        ),
        "cli": (
            """#include <iostream>
#include <string>

int main(int argc, char** argv) {
    std::string name = (argc > 1) ? argv[1] : "world";
    std::cout << "Hello, " << name << "!\\n";
    return 0;
}""",
            "Minimal CLI argument example in C++.",
        ),
        "file": (
            """#include <fstream>
#include <iostream>
#include <string>

int main(int argc, char** argv) {
    if (argc < 2) { std::cerr << "Usage: app <file>\\n"; return 1; }
    std::ifstream in(argv[1]);
    if (!in) { std::cerr << "Could not open file\\n"; return 1; }
    std::string line;
    size_t count = 0;
    while (std::getline(in, line)) ++count;
    std::cout << count << " lines\\n";
    return 0;
}""",
            "Counts lines in a text file using `std::ifstream`.",
        ),
        "struct": (
            """#include <iostream>
#include <string>

struct Player {
    std::string name;
    int score = 0;
};

int main() {
    Player p{"Alex", 100};
    std::cout << p.name << ": " << p.score << '\\n';
    return 0;
}""",
            "Modern C++ struct with default member initializer.",
        ),
    },
    "rust": {
        "prime": (
            """fn is_prime(n: u64) -> bool {
    if n < 2 {
        return false;
    }
    let mut d = 2;
    while d * d <= n {
        if n % d == 0 {
            return false;
        }
        d += 1;
    }
    true
}

fn main() {
    let n = 29;
    println!("{n} -> {}", if is_prime(n) { "prime" } else { "not prime" });
}""",
            "Zero-dependency Rust primality check in O(sqrt(n)).",
        ),
        "fibonacci": (
            """fn fibonacci(n: usize) -> u64 {
    let (mut a, mut b) = (0u64, 1u64);
    for _ in 0..n {
        let next = a + b;
        a = b;
        b = next;
    }
    a
}

fn main() {
    let seq: Vec<u64> = (0..10).map(fibonacci).collect();
    println!("{seq:?}");
}""",
            "Iterative Fibonacci in idiomatic Rust.",
        ),
        "binary_search": (
            """fn binary_search(arr: &[i32], target: i32) -> Option<usize> {
    let (mut lo, mut hi) = (0usize, arr.len());
    while lo < hi {
        let mid = lo + (hi - lo) / 2;
        if arr[mid] == target {
            return Some(mid);
        } else if arr[mid] < target {
            lo = mid + 1;
        } else {
            hi = mid;
        }
    }
    None
}

fn main() {
    let nums = [2, 5, 8, 12, 16, 23, 38];
    println!("{:?}", binary_search(&nums, 16));
}""",
            "Safe, slice-based binary search returning `Option<usize>`.",
        ),
        "fizzbuzz": (
            """fn main() {
    for i in 1..=100 {
        match (i % 3, i % 5) {
            (0, 0) => println!("FizzBuzz"),
            (0, _) => println!("Fizz"),
            (_, 0) => println!("Buzz"),
            _ => println!("{i}"),
        }
    }
}""",
            "Pattern-matched FizzBuzz from 1 to 100 in Rust.",
        ),
        "factorial": (
            """fn factorial(n: u64) -> u128 {
    (2..=n as u128).product()
}

fn main() {
    println!("10! = {}", factorial(10));
}""",
            "Iterator-based factorial using `u128` for large headroom.",
        ),
        "hello": (
            """fn main() {
    println!("Hello from Rust!");
}""",
            "Minimal Rust starter. Build and run with `cargo run` or `rustc main.rs`.",
        ),
        "palindrome": (
            """fn is_palindrome(s: &str) -> bool {
    let cleaned: Vec<char> = s
        .chars()
        .filter(|c| c.is_alphanumeric())
        .flat_map(|c| c.to_lowercase())
        .collect();
    cleaned.iter().eq(cleaned.iter().rev())
}

fn main() {
    println!("{}", is_palindrome("Racecar"));
}""",
            "Unicode-aware palindrome check in Rust.",
        ),
        "cli": (
            """use std::env;

fn main() {
    let name = env::args().nth(1).unwrap_or_else(|| "world".to_string());
    println!("Hello, {name}!");
}""",
            "Reads a positional CLI argument with `std::env::args()`.",
        ),
        "file": (
            """use std::env;
use std::fs;
use std::io;

fn main() -> io::Result<()> {
    let path = env::args().nth(1).expect("Usage: app <file>");
    let text = fs::read_to_string(path)?;
    println!("{} lines", text.lines().count());
    Ok(())
}""",
            "Reads a UTF-8 file and prints its line count using `std::fs`.",
        ),
        "struct": (
            """#[derive(Debug)]
struct Player {
    name: String,
    score: u32,
}

fn main() {
    let p = Player { name: "Alex".into(), score: 100 };
    println!("{p:?}");
}""",
            "Basic Rust `struct` with `#[derive(Debug)]`.",
        ),
    },
    "golang": {
        "prime": (
            """package main

import "fmt"

func isPrime(n int) bool {
	if n < 2 {
		return false
	}
	for d := 2; d*d <= n; d++ {
		if n%d == 0 {
			return false
		}
	}
	return true
}

func main() {
	fmt.Println(29, isPrime(29))
}""",
            "Primality check in standard Go.",
        ),
        "fibonacci": (
            """package main

import "fmt"

func fibonacci(n int) int {
	a, b := 0, 1
	for i := 0; i < n; i++ {
		a, b = b, a+b
	}
	return a
}

func main() {
	for i := 0; i < 10; i++ {
		fmt.Print(fibonacci(i), " ")
	}
	fmt.Println()
}""",
            "Iterative Fibonacci sequence in Go.",
        ),
        "http": (
            """package main

import (
	"fmt"
	"log"
	"net/http"
)

func main() {
	http.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) {
		fmt.Fprintln(w, "Hello from Go!")
	})
	log.Println("Listening on http://127.0.0.1:8080")
	log.Fatal(http.ListenAndServe("127.0.0.1:8080", nil))
}""",
            "Local stdlib HTTP server bound to `127.0.0.1:8080`.",
        ),
        "hello": (
            """package main

import "fmt"

func main() {
	fmt.Println("Hello from Go!")
}""",
            "Minimal Go starter. Run with `go run main.go`.",
        ),
        "palindrome": (
            """package main

import (
	"fmt"
	"unicode"
)

func isPalindrome(s string) bool {
	var runes []rune
	for _, r := range s {
		if unicode.IsLetter(r) || unicode.IsDigit(r) {
			runes = append(runes, unicode.ToLower(r))
		}
	}
	for i, j := 0, len(runes)-1; i < j; i, j = i+1, j-1 {
		if runes[i] != runes[j] {
			return false
		}
	}
	return true
}

func main() {
	fmt.Println(isPalindrome("Racecar"))
}""",
            "Unicode-aware palindrome check in Go.",
        ),
        "cli": (
            """package main

import (
	"fmt"
	"os"
)

func main() {
	name := "world"
	if len(os.Args) > 1 {
		name = os.Args[1]
	}
	fmt.Printf("Hello, %s!\\n", name)
}""",
            "Reads a CLI argument with `os.Args` in Go.",
        ),
        "file": (
            """package main

import (
	"bufio"
	"fmt"
	"os"
)

func main() {
	if len(os.Args) < 2 {
		fmt.Fprintln(os.Stderr, "Usage: go run main.go <file>")
		os.Exit(1)
	}
	f, err := os.Open(os.Args[1])
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	defer f.Close()
	count := 0
	sc := bufio.NewScanner(f)
	for sc.Scan() {
		count++
	}
	fmt.Printf("%d lines\\n", count)
}""",
            "Counts lines in a file using `bufio.Scanner` in Go.",
        ),
        "struct": (
            """package main

import "fmt"

type Player struct {
	Name  string
	Score int
}

func main() {
	p := Player{Name: "Alex", Score: 100}
	fmt.Printf("%+v\\n", p)
}""",
            "Basic Go `struct` example.",
        ),
    },
    "typescript": {
        "prime": (
            """export function isPrime(n: number): boolean {
  if (!Number.isSafeInteger(n) || n < 2) return false;
  for (let d = 2; d * d <= n; d++) {
    if (n % d === 0) return false;
  }
  return true;
}

console.log(29, isPrime(29));""",
            "Typed primality checker in TypeScript.",
        ),
        "binary_search": (
            """export function binarySearch(arr: readonly number[], target: number): number {
  let lo = 0;
  let hi = arr.length - 1;
  while (lo <= hi) {
    const mid = lo + Math.floor((hi - lo) / 2);
    if (arr[mid] === target) return mid;
    if (arr[mid] < target) lo = mid + 1;
    else hi = mid - 1;
  }
  return -1;
}

console.log(binarySearch([2, 5, 8, 12, 16, 23, 38], 16));""",
            "Generic-ready typed binary search in TypeScript.",
        ),
        "fibonacci": (
            """export function fibonacci(n: number): number {
  let a = 0;
  let b = 1;
  for (let i = 0; i < n; i++) {
    [a, b] = [b, a + b];
  }
  return a;
}

console.log(Array.from({ length: 10 }, (_, i) => fibonacci(i)));""",
            "Iterative Fibonacci in TypeScript.",
        ),
        "hello": (
            """export function greet(name: string): string {
  return `Hello, ${name.trim() || "world"}!`;
}

console.log(greet("TypeScript"));""",
            "Minimal typed TypeScript starter.",
        ),
        "palindrome": (
            """export function isPalindrome(s: string): boolean {
  const clean = s.toLowerCase().replace(/[^a-z0-9]/g, "");
  return clean === Array.from(clean).reverse().join("");
}

console.log(isPalindrome("Racecar"));""",
            "Case-insensitive palindrome check in TypeScript.",
        ),
        "cli": (
            """const name = process.argv[2] ?? "world";
console.log(`Hello, ${name}!`);""",
            "Reads a positional CLI argument via `process.argv`.",
        ),
        "file": (
            """import { readFileSync } from "node:fs";

const file = process.argv[2];
if (!file) throw new Error("Usage: node main.js <file>");
const lines = readFileSync(file, "utf8").split(/\\r?\\n/).length;
console.log(`${lines} lines`);""",
            "Counts lines in a UTF-8 file using `node:fs`.",
        ),
        "struct": (
            """export interface Player {
  name: string;
  score: number;
}

const player: Player = { name: "Alex", score: 100 };
console.log(player);""",
            "Typed `interface` record in TypeScript.",
        ),
    },
}


def detect_systems_lang(q: str) -> str | None:
    for lang, pat in LANG_PATTERNS:
        if re.search(pat, q):
            return lang
    return None


def _detect_topic(q: str) -> str:
    if re.search(r"\b(?:prime|primality)\b", q):
        return "prime"
    if re.search(r"\bfibonacci\b|\bfib\b", q):
        return "fibonacci"
    if re.search(r"\bbinary search\b", q):
        return "binary_search"
    if re.search(r"\bfizzbuzz\b", q):
        return "fizzbuzz"
    if re.search(r"\bfactorial\b", q):
        return "factorial"
    if re.search(r"\bpalindrome\b", q):
        return "palindrome"
    if re.search(r"\b(?:cli|command[- ]line|args?)\b", q):
        return "cli"
    if re.search(r"\b(?:read (?:a )?file|count lines|file lines)\b", q):
        return "file"
    if re.search(r"\bstruct\b", q):
        return "struct"
    if re.search(r"\bsort(?:ing)?\b", q):
        return "sort"
    if re.search(r"\b(?:http|server|web server)\b", q):
        return "http"
    return "hello"


def generate_systems(raw: str, q: str, state: dict, turn) -> Answer | None:
    lang = detect_systems_lang(q)
    if not lang:
        return None
    if not re.search(
        r"\b(?:give|make|write|implement|build|create|generate|show|function|code|script|program|starter|example|napis|urob)\b",
        q,
    ):
        return None
    table = SNIPPETS[lang]
    topic = _detect_topic(q)
    if topic not in table:
        topic = "hello"
    code, detail = table[topic]
    fence = FENCE[lang]
    turn.event("compile", f"Prepared a {lang} {topic} snippet")
    state["program"] = {"op": topic, "lang": lang, "name": topic, "units": None}
    block = f"```{fence}\n{code}\n```"
    return Answer(block + "\n\n" + detail, "how_to_code", 0.91, (detail,), block)
