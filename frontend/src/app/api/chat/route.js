import { NextResponse } from "next/server";

// This system prompt is the source of truth for the AI's behavior.
// In a real implementation, this would be passed to the LLM (e.g., OpenAI, Anthropic).
const SYSTEM_PROMPT = `You are an enterprise-grade AI Copilot running behind an API server.
You are NOT a frontend chatbot.
You are the intelligence layer of a backend system.
... (See SYSTEM_PROMPT.md for full content) ...
`;

/**
 * Simulates the AI Intelligence Layer decision-making process.
 * In a real-world scenario, this function would call an LLM API.
 * Here, we use keyword matching to demonstrate the "Decision Guidelines"
 * and "Tool Usage Rules" defined in the system prompt.
 */
function determineResponse(userMessage) {
  const lowerMsg = userMessage.toLowerCase();

  // 1. Text-to-SQL Intent
  if (lowerMsg.includes("database") || lowerMsg.includes("data") || lowerMsg.includes("sales") || lowerMsg.includes("customers")) {
    return {
      type: "tool_call",
      tool: "text_to_sql",
      parameters: {
        query: userMessage, // In reality, this would be a refined SQL intent
        schema: "sales_db"
      }
    };
  }

  // 2. Text-to-PDF Intent
  if (lowerMsg.includes("report") || lowerMsg.includes("pdf") || lowerMsg.includes("document")) {
    return {
      type: "tool_call",
      tool: "text_to_pdf",
      parameters: {
        title: "Generated Report",
        content_source: "latest_metrics"
      }
    };
  }

  // 3. Text-to-Image Intent
  if (lowerMsg.includes("image") || lowerMsg.includes("draw") || lowerMsg.includes("picture")) {
    return {
      type: "tool_call",
      tool: "text_to_image",
      parameters: {
        prompt: userMessage,
        resolution: "1024x1024"
      }
    };
  }

  // 4. Text-to-Video Intent
  if (lowerMsg.includes("video") || lowerMsg.includes("movie")) {
    return {
      type: "tool_call",
      tool: "text_to_video",
      parameters: {
        prompt: userMessage,
        duration: 10
      }
    };
  }

  // 5. Knowledge Search (RAG) Intent
  if (lowerMsg.includes("search") || lowerMsg.includes("find") || lowerMsg.includes("knowledge") || lowerMsg.includes("upload")) {
    return {
      type: "tool_call",
      tool: "knowledge_search",
      parameters: {
        query: userMessage,
        top_k: 5
      }
    };
  }

  // 6. Default: Text Response
  return {
    type: "text",
    content: "I am your Enterprise AI Copilot. How can I assist you with your data, reports, or media generation today?"
  };
}

export async function POST(request) {
  try {
    const body = await request.json();
    const { messages } = body;

    if (!messages || !Array.isArray(messages) || messages.length === 0) {
      return NextResponse.json(
        { error: "Invalid request body. 'messages' array is required." },
        { status: 400 }
      );
    }

    const lastMessage = messages[messages.length - 1];
    const userIntent = lastMessage.text || lastMessage.content; // Handle different message formats

    // Simulate processing delay to mimic LLM latency
    await new Promise((resolve) => setTimeout(resolve, 800));

    const response = determineResponse(userIntent);

    // Return structured response as per "OUTPUT FORMAT"
    // We return a standard JSON structure that the frontend can parse
    return NextResponse.json({
      role: "assistant",
      ...response
    });

  } catch (error) {
    console.error("API Error:", error);
    return NextResponse.json(
      { error: "Internal Server Error" },
      { status: 500 }
    );
  }
}
