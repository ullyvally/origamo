#pragma once
// Developer-only live AI bridge client.
//
// The game never links Python or a model runtime.  When the developer console
// starts an AI preview it uses this small TCP client to ask an already-loaded
// Python bridge (python -m origamo_ai.bridge) which option to play for the
// visible state.  Nothing here runs unless the user explicitly types an
// `ai <model>` console command, so normal play is unaffected.
//
// The handshake is deliberately non-blocking: opening the socket is immediate
// on loopback, and the greeting plus the (possibly slow) model load are polled
// by the caller so the level and its developer window can appear right away and
// report what is happening instead of freezing on a hidden load.
#include <cstdint>
#include <string>
#include <utility>
#include <vector>

// Semantic outcome codes shared with the Python bridge (learning_env.SemanticOutcome).
enum AiSemanticOutcome { AI_OUTCOME_NONE=0,AI_OUTCOME_PICKED=1,AI_OUTCOME_ROTATED=2,
  AI_OUTCOME_PLACEMENT_ACCEPTED=3,AI_OUTCOME_PLACEMENT_REJECTED=4,AI_OUTCOME_DUMP_STARTED=5,
  AI_OUTCOME_DUMP_BLOCKED=6,AI_OUTCOME_INVALID=7 };

// Candidate option kinds (candidate_options.CandidateKind).
enum AiCandidateKind { AI_TRY=0,AI_PICK_ONLY=1,AI_PICK_DUMP=2,AI_WAIT=3,AI_TRY_SELECTED=4,AI_DUMP=5 };

struct AiTargetRecord { int id=0,x=0,y=0,kind=0,state=0,group=0,variant=0; };
struct AiPieceRecord { int id=0,type=0,orientation=0,x=0,y=0,area=0; };
struct AiObservation {
  int level=0,difficulty=0,ticks=0,dumped=0,status=0;
  bool selected_active=false;
  int selected_type=0,selected_orientation=0;
  std::vector<AiTargetRecord> targets;
  std::vector<AiPieceRecord> pieces;
};

struct AiOption {
  int kind=-1,piece_id=-1,rotation=0,target_id=-1,anchor=0,duration=0;
  double q=0.0;
  std::string family;
  bool valid()const{return kind>=0;}
};

class AiBridgeClient {
public:
  AiBridgeClient();
  ~AiBridgeClient();
  AiBridgeClient(const AiBridgeClient&)=delete;
  AiBridgeClient& operator=(const AiBridgeClient&)=delete;

  // Opens the connection (socket + connect only, no reads).  Loops back
  // immediately; the greeting is consumed by poll_handshake().
  bool open(const std::string& host,int port,std::string& error);
  void close();
  bool connected()const{return socket_!=invalid_socket();}

  // Queues the optional `USE <name>` request.  Safe to call right after
  // open(): the bridge emits its greeting first and then the USE reply, and
  // poll_handshake() consumes both in order.  An empty name skips the request.
  bool start_use(const std::string& name,std::string& error);

  // Advances the non-blocking handshake: first the greeting line, then the USE
  // ready block.  Returns Waiting until the model is ready, then Ready, or
  // Failed with `error` set.
  enum class Handshake { Waiting,Ready,Failed };
  Handshake poll_handshake(std::string& error);

  // Sends the visible state (and the outcome of the previously returned option)
  // and reads the next option.  Returns false with `error` set on any transport
  // or protocol failure; the caller then ends the AI preview without touching
  // normal gameplay state.
  bool request(const AiObservation& observation,bool have_outcome,int last_native_outcome,
               bool aborted,AiOption& option,std::string& error);
  const std::string& model_name()const{return model_name_;}
  // Descriptive key/value pairs the bridge reports for the loaded model
  // (architecture, extraction rule, temperature, ...).  The game never parses
  // a model file; it only displays what the bridge announces.
  const std::vector<std::pair<std::string,std::string>>& model_params()const{return model_params_;}
private:
  using Socket=std::intptr_t;
  static Socket invalid_socket();
  enum class LineRead { Line,Pending,Error };
  // Reads one line if one is already available; never blocks.
  LineRead read_line_nowait(std::string& line,std::string& error);
  bool readable_now()const;
  // Parses one `READY`/`PARAM`/`ERROR`/`END` line of a ready block.
  bool parse_ready_line(const std::string& line,bool& end,std::string& error);
  // Sets the socket response timeout (also used to tell a slow reply from a
  // closed connection, so a model load is not mistaken for a disconnect).
  void apply_timeout(int milliseconds);
  bool read_line(std::string& line,std::string& error);
  Socket socket_=-1;
  std::string model_name_,receive_buffer_;
  std::vector<std::pair<std::string,std::string>> model_params_;
  enum class Phase { Greeting,UseReply,Done };
  Phase phase_=Phase::Done;
  bool use_queued_=false;
};
